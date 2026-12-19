"""Audit ordinary engineering edits before the first technical release.

Initial proposal generation has no captured baseline yet and does not produce
change records. Purchasing's validated released-line helpers deliberately use
their existing audit path and do not pass through these public CRUD methods.
"""
from contextlib import contextmanager
from contextvars import ContextVar
from copy import deepcopy

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError
from odoo.fields import Command

from .sab_bom_material_control import _engineer, _service
from .sab_material_logic import totals


_TECHNICAL_EDIT = ContextVar('sab_material_technical_edit', default=None)


def _rows(bom):
    sequences = {line.id: line.sequence for line in bom.line_ids}
    return [{**row, 'sequence': sequences[row['id']]} for row in bom._sab_material_rows()]


def _comparable(row):
    # ORM writes update write_date even when every business value stays the
    # same. Empty note representations likewise do not constitute a revision.
    values = {key: value for key, value in row.items() if key != 'write_date'}
    values['note'] = values.get('note') or ''
    return values


def _capture(state, boms, operation):
    managed = boms.exists().filtered(
        lambda bom: bom.sab_cabinet_first and bom.bom_scope == 'cabinet')
    if not managed:
        return
    if managed.filtered(lambda bom: bom.state == 'draft'):
        _engineer(boms.env)
    # Read the material only after serializing against release and other edits.
    managed._sab_lock_technical_boms()
    for bom in managed.filtered(
            lambda record: record.state == 'draft' and record.sab_material_baseline_known):
        if bom.id not in state['before']:
            state['before'][bom.id] = (bom, deepcopy(_rows(bom)), operation)


def _reason(before, after, operation):
    old = {row['id']: row for row in before}
    new = {row['id']: row for row in after}
    changed = {
        row_id for row_id in old.keys() | new.keys()
        if _comparable(old.get(row_id, {})) != _comparable(new.get(row_id, {}))
    }
    notes = []
    for row_id in sorted(changed):
        note = ((new.get(row_id) or old.get(row_id) or {}).get('note') or '').strip()
        if note and note not in notes:
            notes.append(note)
    return operation + ('\n' + '\n'.join(notes) if notes else '')


def _record_changes(state):
    env = state['env']
    for bom_id in sorted(state['before']):
        bom, before, operation = state['before'][bom_id]
        after = _rows(bom)
        if [_comparable(row) for row in before] == [_comparable(row) for row in after]:
            continue
        try:
            before_ek = totals(before)['normal']
            after_ek = totals(after)['normal']
        except ValueError as error:
            raise ValidationError(str(error)) from error
        # Service privilege is confined to the audit and its revision marker;
        # the material edit itself always uses normal ACLs and model guards.
        with _service():
            env['sab.bom.material.change'].sudo().create({
                'bom_id': bom.id,
                'reason': _reason(before, after, operation),
                'before_values': before,
                'after_values': after,
                'changed_by_id': state['user_id'],
                'changed_at': fields.Datetime.now(),
                'cabinet_ids': [Command.set([bom.id])],
                'before_ek': before_ek,
                'after_ek': after_ek,
            })
            bom._sab_material_metadata({'sab_material_revision': bom.sab_material_revision + 1})


@contextmanager
def _technical_edit(env, boms, operation):
    active = _TECHNICAL_EDIT.get()
    if active is not None:
        # Nested product/default normalization joins the same operation. Newly
        # affected cabinets are captured before their first nested mutation.
        _capture(active, boms, operation)
        yield
        return
    state = {'env': env, 'user_id': env.user.id, 'before': {}}
    with env.cr.savepoint():
        token = _TECHNICAL_EDIT.set(state)
        try:
            _capture(state, boms, operation)
            yield
            _record_changes(state)
        finally:
            _TECHNICAL_EDIT.reset(token)


class TechnicalMaterialBomAudit(models.Model):
    _inherit = 'sab.project.bom'

    def write(self, vals):
        if 'line_ids' not in vals:
            return super().write(vals)
        # A single form save may update, add and remove several rows. Its
        # nested line commands constitute one complete revision per cabinet.
        with _technical_edit(self.env, self, _('Technik: Materialliste geändert')):
            return super().write(vals)


class TechnicalMaterialAudit(models.Model):
    _inherit = 'sab.project.bom.line'

    @api.model_create_multi
    def create(self, vals_list):
        default_bom = self.default_get(['bom_id']).get('bom_id') if any(
            'bom_id' not in values for values in vals_list) else False
        bom_ids = {values.get('bom_id', default_bom) for values in vals_list}
        boms = self.env['sab.project.bom'].browse([bom_id for bom_id in bom_ids if bom_id])
        with _technical_edit(self.env, boms, _('Technik: Materialposition ergänzt')):
            return super().create(vals_list)

    def write(self, vals):
        boms = self.mapped('bom_id')
        if vals.get('bom_id'):
            boms |= self.env['sab.project.bom'].browse(vals['bom_id'])
        with _technical_edit(self.env, boms, _('Technik: Materialposition geändert')):
            return super().write(vals)

    def unlink(self):
        with _technical_edit(self.env, self.mapped('bom_id'), _('Technik: Materialposition entfernt')):
            return super().unlink()
