"""Monotonic product-rule revision for future article approval snapshots.

This does not grant or enforce article approval and never edits orders.
"""
from odoo import api, fields, models
from odoo.exceptions import AccessError


_RULE_FIELDS = frozenset({'sab_purchase_signal', 'sab_purchase_max_quantity',
                          'uom_id', 'company_id'})
_REVISION = 'sab_purchase_rule_revision'


def next_revision(current, before, updates):
    """Return a new revision only for an explicitly changed rule value."""
    if any(before[name] != updates[name] for name in _RULE_FIELDS.intersection(updates)):
        return max(1, current or 0) + 1
    return None


class ProductTemplateSignalRevision(models.Model):
    _inherit = 'product.template'

    sab_purchase_rule_revision = fields.Integer(
        string='Artikel-Ampel Regelrevision', default=1, required=True,
        readonly=True, copy=False,
    )

    @api.model_create_multi
    def create(self, vals_list):
        # Neither a supplied value nor default_* context may choose the revision.
        return super().create([{**vals, _REVISION: 1} for vals in vals_list])

    def write(self, vals):
        if _REVISION in vals:
            raise AccessError('Die Artikel-Ampel-Regelrevision wird ausschließlich systemseitig vergeben.')
        if not self or not _RULE_FIELDS.intersection(vals):
            return super().write(vals)

        self.check_access('write')
        refresh = sorted(_RULE_FIELDS | {_REVISION})
        self.flush_recordset(refresh)
        self.env.cr.execute(
            'SELECT id FROM product_template WHERE id IN %s ORDER BY id FOR UPDATE',
            [tuple(sorted(self.ids))],
        )
        self.invalidate_recordset(refresh, flush=False)
        groups = {}
        for template in self:
            before = {name: template[name].id if name in ('uom_id', 'company_id')
                      else template[name] for name in _RULE_FIELDS}
            revision = next_revision(template.sab_purchase_rule_revision, before, vals)
            groups[revision] = groups.get(revision, self.browse()) | template
        result = True
        for revision, templates in groups.items():
            values = dict(vals)
            if revision is not None:
                values[_REVISION] = revision
            result = super(ProductTemplateSignalRevision, templates).write(values) and result
        return result
