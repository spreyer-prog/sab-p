"""Monotonic revision of explicit purchase-line approval scope edits.

Metadata only: no approval is granted and no order transition is changed.
"""
from odoo import api, fields, models
from odoo.exceptions import AccessError


_SCOPE_FIELDS = frozenset({'order_id', 'product_id', 'product_qty',
                           'product_uom_id', 'display_type'})
_RELATIONAL_FIELDS = frozenset({'order_id', 'product_id', 'product_uom_id'})
_REVISION = 'sab_purchase_line_revision'


def next_line_revision(current, before, updates):
    """One increment for any explicit scope change, including restoration."""
    for name in _SCOPE_FIELDS.intersection(updates):
        previous, value = before[name], updates[name]
        if name in _RELATIONAL_FIELDS or name == 'display_type':
            previous, value = previous or False, value or False
        if previous != value:
            return max(1, current or 0) + 1
    return None


class PurchaseOrderLineSignalRevision(models.Model):
    _inherit = 'purchase.order.line'

    sab_purchase_line_revision = fields.Integer(
        string='Artikel-Ampel Positionsrevision', default=1, required=True,
        readonly=True, copy=False,
    )

    @api.model_create_multi
    def create(self, vals_list):
        return super().create([{**vals, _REVISION: 1} for vals in vals_list])

    def write(self, vals):
        if _REVISION in vals:
            raise AccessError('Die Artikel-Ampel-Positionsrevision wird ausschließlich systemseitig vergeben.')
        if not self or not _SCOPE_FIELDS.intersection(vals):
            return super().write(vals)
        self.check_access('write')
        refresh = sorted(_SCOPE_FIELDS | {_REVISION})
        self.flush_recordset(refresh)
        self.env.cr.execute(
            'SELECT id FROM purchase_order_line WHERE id IN %s ORDER BY id FOR UPDATE',
            [tuple(sorted(self.ids))],
        )
        self.invalidate_recordset(refresh, flush=False)
        groups = {}
        for line in self:
            before = {name: line[name].id if name in _RELATIONAL_FIELDS else line[name]
                      for name in _SCOPE_FIELDS}
            revision = next_line_revision(line.sab_purchase_line_revision, before, vals)
            groups[revision] = groups.get(revision, self.browse()) | line
        result = True
        for revision, lines in groups.items():
            values = dict(vals)
            if revision is not None:
                values[_REVISION] = revision
            result = super(PurchaseOrderLineSignalRevision, lines).write(values) and result
        return result
