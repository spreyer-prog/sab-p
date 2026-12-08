"""Monotonic UoM definition revisions for a future approval key.

No purchasing transition is changed. Ancestors are included without writing
revisions to every descendant when a shared conversion definition changes.
"""
from odoo import api, fields, models
from odoo.exceptions import AccessError, ValidationError


_SCOPE_FIELDS = frozenset({'relative_uom_id', 'relative_factor'})
_REVISION = 'sab_purchase_uom_revision'


def next_uom_revision(current, before, updates):
    for name in _SCOPE_FIELDS.intersection(updates):
        previous, value = before[name], updates[name]
        if name == 'relative_uom_id':
            previous, value = previous or False, value or False
        if previous != value:
            return max(1, current or 0) + 1
    return None


class UomSignalRevision(models.Model):
    _inherit = 'uom.uom'

    sab_purchase_uom_revision = fields.Integer(
        string='Artikel-Ampel Mengeneinheitenrevision', default=1,
        required=True, readonly=True, copy=False,
    )

    @api.model_create_multi
    def create(self, vals_list):
        return super().create([{**vals, _REVISION: 1} for vals in vals_list])

    def write(self, vals):
        if _REVISION in vals:
            raise AccessError('Die Artikel-Ampel-Mengeneinheitenrevision wird ausschließlich systemseitig vergeben.')
        if not self or not _SCOPE_FIELDS.intersection(vals):
            return super().write(vals)
        self.check_access('write')
        refresh = sorted(_SCOPE_FIELDS | {_REVISION})
        self.flush_recordset(refresh)
        self.env.cr.execute(
            'SELECT id FROM uom_uom WHERE id IN %s ORDER BY id FOR UPDATE',
            [tuple(sorted(self.ids))],
        )
        self.invalidate_recordset(refresh, flush=False)
        groups = {}
        for unit in self:
            before = {'relative_uom_id': unit.relative_uom_id.id,
                      'relative_factor': unit.relative_factor}
            revision = next_uom_revision(unit.sab_purchase_uom_revision, before, vals)
            groups[revision] = groups.get(revision, self.browse()) | unit
        result = True
        for revision, units in groups.items():
            values = dict(vals)
            if revision is not None:
                values[_REVISION] = revision
            result = super(UomSignalRevision, units).write(values) and result
        return result

    def _sab_signal_revision_chain(self):
        """Leaf-to-root IDs/revisions, including shared conversion ancestors.

        Read only. A future authorization caller must lock and refresh the
        full hierarchy (including both UoM chains) before using this result.
        """
        self.ensure_one()
        chain, seen = [], set()
        unit = self
        while unit:
            unit.check_access('read')
            if unit.id in seen or not unit.id or unit.sab_purchase_uom_revision < 1:
                raise ValidationError('Ungültige Referenzhierarchie der Mengeneinheit.')
            seen.add(unit.id)
            chain.append((unit.id, unit.sab_purchase_uom_revision))
            unit = unit.relative_uom_id
        return tuple(chain)
