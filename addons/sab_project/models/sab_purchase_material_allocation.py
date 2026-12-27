"""Preserve material sources across compatible draft-only commercial grouping."""
from contextvars import ContextVar
from math import isclose, isfinite

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError


_MARKER = 'sab_material_allocation_tracked'
_GROUP = 'sab_material_allocation_grouped'
_IDENTITY_FIELDS = ('sab_purchase_requirement_id', 'sab_free_stock_article_id',
                    'product_id', 'product_uom_id', 'product_qty', 'display_type')
_ERROR = 'Die persistierte Materialzuordnung stimmt nicht mit der Bestellposition überein.'
# Only a prevalidated, locked server-side quantity write may open this scope.
_QUANTITY_WRITE_SCOPE = ContextVar('sab_allocation_quantity_write_scope', default=None)


def _allocation_values(line):
    requirement = line.sab_purchase_requirement_id
    article = line.sab_free_stock_article_id
    if not requirement and not article:
        return None
    if (bool(requirement) == bool(article) or line.display_type
            or not line.order_id.sab_is_suite_order or not line.product_id
            or not line.product_uom_id or not isfinite(line.product_qty)):
        raise ValidationError(_(_ERROR))
    return {
        'requirement_id': requirement.id if requirement else False,
        'stock_article_id': article.id if article else False,
        'allocation_key': ('requirement:%s' % requirement.id if requirement
                           else 'stock:%s' % article.id),
        'product_id': line.product_id.id,
        'uom_id': line.product_uom_id.id,
        'quantity': line.product_qty,
    }


def _assert_allocations(lines, allocations, *, check_quantity=True):
    """Validate singletons and explicit, server-created groups separately."""
    by_line = {}
    for row in allocations:
        by_line.setdefault(row.purchase_line_id.id, []).append(row)
    for line in lines:
        rows = by_line.get(line.id, [])
        grouped = getattr(line, 'sab_material_allocation_grouped', False) is True
        if not line.sab_material_allocation_tracked:
            if rows or grouped:
                raise ValidationError(_(_ERROR))
            continue
        expected = _allocation_values(line)
        if grouped:
            if not expected or not line.sab_purchase_requirement_id or len(rows) < 2:
                raise ValidationError(_(_ERROR))
            keys = set()
            total = 0.0
            stock = 0
            for row in rows:
                requirement = row.requirement_id
                article = row.stock_article_id
                if bool(requirement) == bool(article):
                    raise ValidationError(_(_ERROR))
                key = ('requirement:%s' % requirement.id if requirement else 'stock:%s' % article.id)
                if (row.allocation_key != key or key in keys
                        or row.product_id.id != expected['product_id']
                        or row.uom_id.id != expected['uom_id']
                        or not isfinite(row.quantity) or row.quantity <= 0):
                    raise ValidationError(_(_ERROR))
                total += row.quantity
                stock += bool(article)
                keys.add(key)
            if (expected['allocation_key'] not in keys or stock > 1
                    or not isclose(total, expected['quantity'], rel_tol=0.0, abs_tol=1e-9)):
                raise ValidationError(_(_ERROR))
            continue
        if not expected or len(rows) != 1:
            raise ValidationError(_(_ERROR))
        row = rows[0]
        if (row.requirement_id.id if row.requirement_id else False) != expected['requirement_id']:
            raise ValidationError(_(_ERROR))
        if ((row.stock_article_id.id if row.stock_article_id else False) != expected['stock_article_id']
                or row.allocation_key != expected['allocation_key']
                or row.product_id.id != expected['product_id']):
            raise ValidationError(_(_ERROR))
        if check_quantity and (row.uom_id.id != expected['uom_id']
                or not isfinite(row.quantity)
                or not isclose(row.quantity, expected['quantity'], rel_tol=0.0, abs_tol=1e-9)):
            raise ValidationError(_(_ERROR))
    return True


class SabPurchaseMaterialAllocation(models.Model):
    _name = 'sab.purchase.material.allocation'
    _description = 'Private native Bestellmaterialzuordnung'
    _order = 'purchase_line_id, id'

    purchase_line_id = fields.Many2one('purchase.order.line', required=True, index=True,
                                       ondelete='cascade', readonly=True)
    requirement_id = fields.Many2one('sab.purchase.requirement', index=True,
                                     ondelete='restrict', readonly=True)
    stock_article_id = fields.Many2one('sab.supplier.product', ondelete='restrict', readonly=True)
    allocation_key = fields.Char(required=True, readonly=True)
    product_id = fields.Many2one('product.product', required=True, ondelete='restrict', readonly=True)
    uom_id = fields.Many2one('uom.uom', required=True, ondelete='restrict', readonly=True)
    quantity = fields.Float(required=True, digits='Product Unit', readonly=True)
    initial_uom_id = fields.Many2one('uom.uom', required=True, ondelete='restrict', readonly=True)
    initial_quantity = fields.Float(required=True, digits='Product Unit', readonly=True)

    _unique_source = models.Constraint('UNIQUE(purchase_line_id, allocation_key)',
                                       'Eine Materialquelle darf pro Bestellposition nur einmal zugeordnet werden.')
    _one_source = models.Constraint('CHECK((requirement_id IS NOT NULL) <> (stock_article_id IS NOT NULL))',
                                    'Eine Materialzuordnung benötigt genau eine Herkunft.')

    @api.model_create_multi
    def create(self, vals_list):
        raise AccessError(_('Materialzuordnungen werden ausschließlich über die native Bestellposition erzeugt.'))

    def write(self, vals):
        raise AccessError(_('Materialzuordnungen dürfen nicht direkt geändert werden.'))

    @api.ondelete(at_uninstall=False)
    def _unlink_except_native_line(self):
        raise AccessError(_('Materialzuordnungen dürfen nicht direkt gelöscht werden.'))

    @api.model
    def _sab_create_singletons(self, lines):
        vals_list = []
        for line in lines:
            vals = _allocation_values(line)
            if vals:
                vals_list.append(dict(vals, purchase_line_id=line.id,
                                      initial_quantity=vals['quantity'], initial_uom_id=vals['uom_id']))
        return super(SabPurchaseMaterialAllocation, self.sudo()).create(vals_list) if vals_list else self.browse()

    def _sab_sync_singletons(self, lines):
        _assert_allocations(lines, self, check_quantity=False)
        by_id = {line.id: line for line in lines}
        for row in self:
            line = by_id[row.purchase_line_id.id]
            if getattr(line, 'sab_material_allocation_grouped', False) is True:
                continue
            if row.uom_id != line.product_uom_id or row.quantity != line.product_qty:
                super(SabPurchaseMaterialAllocation, row).write({
                    'quantity': line.product_qty, 'uom_id': line.product_uom_id.id,
                })
        return _assert_allocations(lines, self)


class PurchaseOrderLineSabAllocation(models.Model):
    _inherit = 'purchase.order.line'

    sab_material_allocation_grouped = fields.Boolean(
        default=False, readonly=True, copy=False, string='Gebündelte Materialzuordnungen')
    sab_material_allocation_tracked = fields.Boolean(default=False, readonly=True, copy=False,
                                                     string='Persistierte Materialzuordnung')
    sab_material_allocation_status = fields.Selection([
        ('legacy', 'Altbestand'), ('valid', 'Zuordnung geprüft'), ('invalid', 'Zuordnung prüfen'),
    ], compute='_compute_sab_material_allocation_status', string='Materialzuordnung')

    sab_grouped_allocation_summary = fields.Char(
        string='Interne Bestellzuordnungen', compute='_compute_sab_grouped_allocation_summary',
        compute_sudo=False, readonly=True,
        help='Bestellte Mengen je Materialquelle, einschließlich etwaiger Mindestbestandsauffüllung; keine gebuchten oder reservierten Mengen.')

    @api.depends_context('uid', 'company', 'lang')
    @api.depends(_MARKER, _GROUP, 'product_qty', 'product_uom_id')
    def _compute_sab_grouped_allocation_summary(self):
        for line in self:
            line.sab_grouped_allocation_summary = False
            if not line.id or not line.sab_material_allocation_grouped:
                continue
            try:
                line.check_access('read')
                rows = line._sab_allocation_rows()
                _assert_allocations(line, rows)
                quantities = {}
                labels = {}
                for row in rows:
                    requirement = row.requirement_id.with_env(line.env)
                    if requirement:
                        requirement.check_access('read')
                        project = requirement.project_id
                        cabinet = requirement.source_cabinet_bom_id
                        project.check_access('read')
                        cabinet.check_access('read')
                        usage = requirement.bom_line_id.sab_extra_material_usage or ''
                        key = (0, project.id or 0, cabinet.id or 0, usage)
                        labels[key] = '%s / %s' % (project.display_name or _('Ohne Projekt'),
                                                    cabinet.name or _('Ohne Verteiler'))
                        if usage:
                            labels[key] += ' · ' + (_('NTG') if usage == 'ntg' else _('Intern'))
                    else:
                        key = (1, 0, 0)
                        labels[key] = _('Freier Lagerbedarf')
                    quantities[key] = quantities.get(key, 0.0) + row.quantity
                line.sab_grouped_allocation_summary = '; '.join(
                    '%s: %s' % (labels[key], format(quantities[key], '.15g'))
                    for key in sorted(quantities))
            except AccessError:
                line.sab_grouped_allocation_summary = _('Zuordnungen nicht vollständig einsehbar')
            except ValidationError:
                line.sab_grouped_allocation_summary = _('Materialzuordnung prüfen')

    def action_sab_view_line_material_requirements(self):
        self.ensure_one()
        self.check_access('read')
        if (not self.order_id.sab_is_suite_order or not self.sab_material_allocation_grouped
                or not (self.env.user.has_group('sab_project.group_sab_purchasing')
                        or self.env.user.has_group('base.group_system'))):
            raise AccessError(_('Keine Berechtigung für diese Materialzuordnungen.'))
        requirements = self._sab_material_requirements()
        requirements.check_access('read')
        action = self.order_id.action_sab_view_material_requirements()
        action['domain'] = [('id', 'in', requirements.ids)]
        return action

    def _sab_allocation_rows(self):
        return self.env['sab.purchase.material.allocation'].sudo().search([
            ('purchase_line_id', 'in', self.ids),
        ])

    def _sab_check_persisted_material_allocations(self):
        return _assert_allocations(self, self._sab_allocation_rows()) if self else True

    def _sab_material_requirements(self):
        """Return all linked demands under the caller's access rights."""
        groups = self.filtered(_GROUP)
        requirements = (self - groups).mapped('sab_purchase_requirement_id')
        if groups:
            groups.check_access('read')
            rows = groups._sab_allocation_rows()
            _assert_allocations(groups, rows)
            requirements |= rows.requirement_id.with_env(self.env)
        return requirements

    def _sab_material_stock_article(self):
        self.ensure_one()
        if not self.sab_material_allocation_grouped:
            return self.sab_free_stock_article_id
        self.check_access('read')
        rows = self._sab_allocation_rows()
        _assert_allocations(self, rows)
        return rows.stock_article_id.with_env(self.env)

    def _sab_requirement_for_new_stock_move(self):
        """Use the persisted source for new movements, never infer missing rows."""
        self.ensure_one()
        if not (self.order_id.sab_is_suite_order or self.sab_material_allocation_tracked):
            return self.sab_purchase_requirement_id
        self.check_access('read')
        rows = self._sab_allocation_rows()
        _assert_allocations(self, rows)
        if not self.sab_material_allocation_tracked:
            return self.sab_purchase_requirement_id
        # Grouped moves are expanded separately by _prepare_stock_moves.
        if getattr(self, 'sab_material_allocation_grouped', False) is True:
            return self.env['sab.purchase.requirement']
        # The private rows are read with sudo; the requirement must not inherit it.
        return rows.requirement_id.with_env(self.env)

    @api.depends(_MARKER, _GROUP, *_IDENTITY_FIELDS)
    def _compute_sab_material_allocation_status(self):
        rows = self._sab_allocation_rows()
        for line in self:
            try:
                _assert_allocations(line, rows.filtered(lambda row: row.purchase_line_id.id == line.id))
                line.sab_material_allocation_status = ('valid' if line.sab_material_allocation_tracked else
                    'legacy' if line.sab_purchase_requirement_id or line.sab_free_stock_article_id else False)
            except ValidationError:
                line.sab_material_allocation_status = 'invalid'

    @api.model_create_multi
    def create(self, vals_list):
        if any(_GROUP in vals for vals in vals_list) or 'default_' + _GROUP in self.env.context:
            raise AccessError(_('Gruppierte Materialzuordnungen werden ausschließlich systemseitig angelegt.'))
        if any(_MARKER in vals for vals in vals_list) or 'default_' + _MARKER in self.env.context:
            raise AccessError(_('Die Materialzuordnungskennzeichnung wird ausschließlich systemseitig gesetzt.'))
        with self.env.cr.savepoint():
            lines = super().create([dict(vals, **{_MARKER: False, _GROUP: False}) for vals in vals_list])
            tracked = lines.filtered(lambda line: line.sab_purchase_requirement_id or line.sab_free_stock_article_id)
            if tracked:
                self.env['sab.purchase.material.allocation']._sab_create_singletons(tracked)
                super(PurchaseOrderLineSabAllocation, tracked).write({_MARKER: True})
                tracked._sab_check_persisted_material_allocations()
        return lines

    def _create_or_update_picking(self):
        # purchase_stock writes the commercial quantity first and creates or
        # adjusts moves before its write() returns. Synchronize at that exact
        # boundary so stock preparation still performs the full strict check.
        scope = _QUANTITY_WRITE_SCOPE.get()
        if scope and scope[0] is self.env.cr and scope[1] == self.env.uid:
            lines = self.filtered(lambda line: line.id in scope[2]
                                  and line.sab_material_allocation_tracked)
            if lines:
                rows = lines._sab_allocation_rows()
                _assert_allocations(lines, rows, check_quantity=False)
                if any(row.uom_id != row.purchase_line_id.product_uom_id for row in rows):
                    raise ValidationError(_(_ERROR))
                rows._sab_sync_singletons(lines)
        return super()._create_or_update_picking()

    def write(self, vals):
        if _GROUP in vals:
            raise AccessError(_('Die Bündelung von Materialzuordnungen wird ausschließlich systemseitig geändert.'))
        if _MARKER in vals:
            raise AccessError(_('Die Materialzuordnungskennzeichnung wird ausschließlich systemseitig gesetzt.'))
        if not self or not (set(_IDENTITY_FIELDS) | {'order_id'}).intersection(vals):
            return super().write(vals)
        if not self.filtered(_MARKER):
            return super().write(vals)
        self.check_access('write')
        with self.env.cr.savepoint():
            self._sab_lock_membership_change(vals.get('order_id'))
            self.invalidate_recordset([_MARKER, *_IDENTITY_FIELDS])
            rows = self._sab_allocation_rows()
            _assert_allocations(self, rows)
            if set(_IDENTITY_FIELDS).intersection(vals):
                for line in self.filtered(_GROUP):
                    for field in set(_IDENTITY_FIELDS).intersection(vals):
                        current = line[field]
                        if (getattr(current, 'id', current) or False) != (vals[field] or False):
                            raise ValidationError(_('Bei gebündelten Positionen bitte Mengen und Materialien am jeweiligen Bedarf prüfen. Entwurfszeile gegebenenfalls löschen und neu erzeugen.'))
            # Do not let a client context or another line borrow this scope.
            # Changes of identity or UoM are deliberately not eligible.
            scope = None
            if ('product_qty' in vals and not
                    (set(vals) & ((set(_IDENTITY_FIELDS) - {'product_qty'}) | {'order_id'}))):
                scope = (self.env.cr, self.env.uid, frozenset(self.ids))
            token = _QUANTITY_WRITE_SCOPE.set(scope)
            try:
                result = super().write(vals)
            finally:
                _QUANTITY_WRITE_SCOPE.reset(token)
            # Flush pending native line computations with this recordset's
            # context before the allocation sync and the savepoint's global
            # flush. In Odoo 19 the latter uses the default transaction env,
            # which does not retain the draft relocation's skip_uom_conversion.
            self.flush_recordset()
            rows._sab_sync_singletons(self)
            self.invalidate_recordset(['sab_material_allocation_status'])
        return result

    def _sab_join_draft_sources(self, source_lines, quantity):
        """Move allocation rows intact, then remove only emptied draft lines.

        Called by the checked private consolidation below. Bypass just the
        singleton synchronizer, retaining native access and revision checks.
        """
        self.ensure_one()
        order = self.order_id
        if (not source_lines or self in source_lines or source_lines.order_id != order
                or order.state != 'draft' or not order.sab_is_suite_order):
            raise ValidationError(_(_ERROR))
        source_rows = source_lines._sab_allocation_rows()
        requirements = source_rows.requirement_id.with_env(self.env)
        if requirements:
            requirements.with_context(sab_standard_purchase_link=True).write({
                'odoo_purchase_line_id': self.id,
            })
        super(SabPurchaseMaterialAllocation, source_rows).write({'purchase_line_id': self.id})
        target = self.with_context(skip_uom_conversion=True)
        super(PurchaseOrderLineSabAllocation, target).write({
            _GROUP: True, 'product_qty': quantity, 'price_unit': self.price_unit,
            'discount': self.discount, 'date_planned': self.date_planned,
        })
        target.flush_recordset()
        self._sab_check_persisted_material_allocations()
        source_lines.unlink()
        order.invalidate_recordset(['order_line', 'sab_requirement_count', 'sab_source_cabinet_bom_ids'])
        self.invalidate_recordset(['sab_material_allocation_status', 'sab_material_usage_state',
                                   'sab_grouped_allocation_summary'])


def _commercial_key(line):
    """Only direct, unbooked supplies with exactly the same commercial terms."""
    from .sab_free_stock_aggregation import _SPECIAL, _TERMS
    if (not line.sab_material_allocation_tracked or line.display_type
            or not line.product_id or not line.product_id.is_storable
            or line.product_uom_id != line.product_id.uom_id
            or not line.date_planned or line.qty_received_method != 'stock_moves'
            or any(getattr(line, field) for field in _SPECIAL if field in line._fields)
            or not all(isfinite(x) for x in (line.product_qty, line.price_unit, line.discount))
            or line.product_qty <= 0 or line.price_unit < 0 or line.discount > 100):
        return None
    article = line.sab_purchase_requirement_id.supplier_product_id or line.sab_free_stock_article_id
    if (not article or article.odoo_product_id != line.product_id
            or article.supplier_id != line.order_id.sab_supplier_id
            or article.supplier_id.partner_id != line.order_id.partner_id
            or not (article.supplier_article_number or '').strip()
            or line.sab_ordered_supplier_article_number != article.supplier_article_number.strip()):
        return None
    # Keep supplemental material separate from free stock and ordinary items.
    # Within one package every cabinet and usage survives on its own allocation.
    requirements = line._sab_material_requirements()
    extra_package = False
    if any(r.bom_line_id.sab_extra_material_usage for r in requirements):
        if (len(requirements.bom_id) != 1 or line._sab_material_stock_article()
                or any(r.bom_line_id.sab_extra_material_usage not in ('ntg', 'internal')
                       or not r.source_cabinet_bom_id for r in requirements)):
            return None
        extra_package = requirements.bom_id.id
    return (line.order_id.id, article.id, line.product_id.id, line.product_uom_id.id,
            line.name, line.price_unit, line.discount, line.date_planned,
            tuple((key, getattr(line, key)) for key in _TERMS if key in line._fields), extra_package)


class _CommercialDifference(Exception):
    pass


class PurchaseOrderSabMaterialGrouping(models.Model):
    _inherit = 'purchase.order'

    def _sab_consolidate_material_lines(self, *, new_draft=False, only_line_id=None, only_line_ids=None):
        from .sab_free_stock_aggregation import (
            order_has_booking_history, order_commercial_totals, same_commercial_totals,
        )
        from .sab_purchase_line_assignment_guard import _lock_requirement_identities
        self.ensure_one()
        self.check_access('write')
        self._sab_lock_membership_heads()
        self.invalidate_recordset(['state', 'order_line', 'sab_is_suite_order'])
        if (self.state != 'draft' or not self.sab_is_suite_order or self.dest_address_id
                or len(self.order_line) < 2 or any(line.display_type for line in self.order_line)):
            return False
        warehouse = self.picking_type_id.warehouse_id
        if (not warehouse or warehouse.reception_steps != 'one_step'
                or self.picking_type_id != warehouse.in_type_id
                or self.picking_type_id.default_location_dest_id != warehouse.lot_stock_id):
            return False
        lines = self.order_line.sorted('id')
        lines._sab_lock_membership_change()
        lines.invalidate_recordset()
        if order_has_booking_history(self):
            return False
        if only_line_ids is not None:
            # A correction must never recombine unrelated commercial lines.
            lines = lines.filtered(lambda row: row.id in only_line_ids)
            if set(lines.ids) != set(only_line_ids):
                raise ValidationError(_(_ERROR))
        # The add-article action may group only the compatible set containing
        # its newly created stock row, never unrelated existing draft groups.
        if only_line_id is not None:
            added = lines.filtered(lambda row: row.id == only_line_id)
            if (len(added) != 1 or not added.sab_free_stock_article_id
                    or added.sab_material_allocation_grouped):
                return False
            lines = lines.filtered(lambda row: row.product_id == added.product_id)
        groups = {}
        for line in lines:
            key = _commercial_key(line)
            if key is not None:
                groups.setdefault(key, []).append(line.id)
        changed = False
        for key, ids in groups.items():
            if len(ids) < 2 or (only_line_id is not None and only_line_id not in ids):
                continue
            group = self.env['purchase.order.line'].browse(ids)
            project_lines = group.filtered('sab_purchase_requirement_id')
            if not project_lines:
                continue
            group.check_access('write')
            requirements = group._sab_material_requirements()
            _lock_requirement_identities(requirements)
            group._sab_check_current_material_identity()
            group._sab_check_bound_material_line()
            rows = group._sab_allocation_rows()
            if len(rows.filtered('stock_article_id')) > 1:
                continue
            if (any(r.supplier_product_id.id != key[1] for r in requirements)
                    or any(row.stock_article_id and row.stock_article_id.id != key[1] for row in rows)):
                raise ValidationError(_(_ERROR))
            target = project_lines[0]
            removed = group - target
            removed.check_access('unlink')
            total = sum(group.mapped('product_qty'))
            if not isfinite(total) or not isclose(total, round(total, 3), rel_tol=0.0, abs_tol=1e-9):
                continue
            amounts = ('price_subtotal', 'price_tax', 'price_total')
            previous = tuple(sum(group.mapped(name)) for name in amounts)
            before = order_commercial_totals(self)
            try:
                with self.env.cr.savepoint():
                    target._sab_join_draft_sources(removed, round(total, 3))
                    target.flush_recordset()
                    # Newly generated RFQs have no reviewed document yet.
                    # Let Odoo round tax per final native line. Preserve the
                    # exact net price and, for existing RFQs, every total.
                    current = tuple(target[name] for name in amounts)
                    if (_commercial_key(target) != key
                            or not isclose(previous[0], current[0], rel_tol=0.0, abs_tol=1e-8)
                            or (not new_draft and (
                                not same_commercial_totals(previous, current)
                                or not same_commercial_totals(before, order_commercial_totals(self))))):
                        raise _CommercialDifference()
                    target._sab_check_current_material_identity()
                    if set(target._sab_allocation_rows().ids) != set(rows.ids):
                        raise ValidationError(_(_ERROR))
            except _CommercialDifference:
                # A line-tax or price rounding difference is a distinct offer.
                # Preserve all original commercial lines and all their sources.
                continue
            changed = True
        return changed


class PurchaseOrderLineSabGroupedUsage(models.Model):
    _inherit = 'purchase.order.line'

    sab_material_usage_state = fields.Selection(selection_add=[
        ('mixed', 'Projekt und freies Lager'),
        ('projects', 'Mehrere Materialbedarfe'),
    ])

    @api.depends('sab_material_allocation_grouped', 'product_qty')
    def _compute_sab_material_usage_state(self):
        super()._compute_sab_material_usage_state()
        for line in self.filtered('sab_material_allocation_grouped'):
            line.sab_material_usage_state = 'mixed' if line._sab_material_stock_article() else 'projects'
