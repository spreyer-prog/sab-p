"""Persist native commercial material allocations without regrouping legacy orders.

The singleton adapter remains authoritative until the stock and billing paths
can consume several allocations per native line. No backfill on module upgrade.
"""
from contextvars import ContextVar
from math import isclose, isfinite

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError


_MARKER = 'sab_material_allocation_tracked'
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
    """The active adapter only accepts the proven singleton mapping."""
    by_line = {}
    for row in allocations:
        by_line.setdefault(row.purchase_line_id.id, []).append(row)
    for line in lines:
        rows = by_line.get(line.id, [])
        if not line.sab_material_allocation_tracked:
            if rows:
                raise ValidationError(_(_ERROR))
            continue
        expected = _allocation_values(line)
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
            if row.uom_id != line.product_uom_id or row.quantity != line.product_qty:
                super(SabPurchaseMaterialAllocation, row).write({
                    'quantity': line.product_qty, 'uom_id': line.product_uom_id.id,
                })
        return _assert_allocations(lines, self)


class PurchaseOrderLineSabAllocation(models.Model):
    _inherit = 'purchase.order.line'

    sab_material_allocation_tracked = fields.Boolean(default=False, readonly=True, copy=False,
                                                     string='Persistierte Materialzuordnung')
    sab_material_allocation_status = fields.Selection([
        ('legacy', 'Altbestand'), ('valid', 'Einzelzuordnung geprüft'), ('invalid', 'Zuordnung prüfen'),
    ], compute='_compute_sab_material_allocation_status', string='Materialzuordnung')

    def _sab_allocation_rows(self):
        return self.env['sab.purchase.material.allocation'].sudo().search([
            ('purchase_line_id', 'in', self.ids),
        ])

    def _sab_check_persisted_material_allocations(self):
        return _assert_allocations(self, self._sab_allocation_rows()) if self else True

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
        # The private rows are read with sudo; the requirement must not inherit it.
        return rows.requirement_id.with_env(self.env)

    @api.depends(_MARKER, *_IDENTITY_FIELDS)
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
        if any(_MARKER in vals for vals in vals_list) or 'default_' + _MARKER in self.env.context:
            raise AccessError(_('Die Materialzuordnungskennzeichnung wird ausschließlich systemseitig gesetzt.'))
        with self.env.cr.savepoint():
            lines = super().create([dict(vals, **{_MARKER: False}) for vals in vals_list])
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
