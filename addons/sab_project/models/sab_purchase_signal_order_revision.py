"""Monotonic company-scope revision on native purchase orders.

Metadata only; the resolver and approval enforcement are not changed here.
"""
from odoo import api, fields, models
from odoo.exceptions import AccessError


_REVISION = 'sab_purchase_order_revision'


def next_order_revision(current, before_company, updates):
    if 'company_id' in updates and (before_company or False) != (updates['company_id'] or False):
        return max(1, current or 0) + 1
    return None


class PurchaseOrderSignalRevision(models.Model):
    _inherit = 'purchase.order'

    sab_purchase_order_revision = fields.Integer(
        string='Artikel-Ampel Bestellrevision', default=1, required=True,
        readonly=True, copy=False,
    )

    @api.model_create_multi
    def create(self, vals_list):
        return super().create([{**vals, _REVISION: 1} for vals in vals_list])

    def write(self, vals):
        if _REVISION in vals:
            raise AccessError('Die Artikel-Ampel-Bestellrevision wird ausschließlich systemseitig vergeben.')
        if not self or 'company_id' not in vals:
            return super().write(vals)
        self.check_access('write')
        refresh = ['company_id', _REVISION]
        self.flush_recordset(refresh)
        self.env.cr.execute(
            'SELECT id FROM purchase_order WHERE id IN %s ORDER BY id FOR UPDATE',
            [tuple(sorted(self.ids))],
        )
        self.invalidate_recordset(refresh, flush=False)
        groups = {}
        for order in self:
            revision = next_order_revision(order.sab_purchase_order_revision, order.company_id.id, vals)
            groups[revision] = groups.get(revision, self.browse()) | order
        result = True
        for revision, orders in groups.items():
            values = dict(vals)
            if revision is not None:
                values[_REVISION] = revision
            result = super(PurchaseOrderSignalRevision, orders).write(values) and result
        return result
