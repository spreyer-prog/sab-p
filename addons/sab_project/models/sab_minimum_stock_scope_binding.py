"""Private persistent planning-scope evidence, not an allocation authorization."""
from fractions import Fraction

from odoo import api, fields, models
from odoo.exceptions import AccessError, ValidationError

from .sab_minimum_stock_requirement_scope import resolve_unbound_requirement_scope


def binding_values(candidate, location_id, uid):
    ids = (*candidate.scope, candidate.requirement_id, candidate.incoming_type_id,
           location_id, uid)
    if len(ids) != 8 or any(type(value) is not int or value <= 0 for value in ids):
        raise ValueError('Invalid planning scope identity')
    if not isinstance(candidate.required, Fraction) or candidate.required <= 0:
        raise ValueError('Invalid planning scope quantity')
    names = ('company_snapshot_id', 'warehouse_snapshot_id', 'product_snapshot_id',
             'uom_snapshot_id', 'requirement_snapshot_id', 'incoming_type_snapshot_id',
             'location_snapshot_id', 'captured_by_uid')
    return dict(zip(names, ids), required_snapshot=str(candidate.required))


class SabMinimumStockScopeBinding(models.Model):
    _name = 'sab.minimum.stock.scope.binding'
    _description = 'SAB-P Lagerplanung – Zuordnungsnachweis'
    _order = 'id desc'

    company_snapshot_id = fields.Integer(required=True, readonly=True, index=True)
    warehouse_snapshot_id = fields.Integer(required=True, readonly=True, index=True)
    product_snapshot_id = fields.Integer(required=True, readonly=True)
    uom_snapshot_id = fields.Integer(required=True, readonly=True)
    requirement_snapshot_id = fields.Integer(required=True, readonly=True, index=True)
    incoming_type_snapshot_id = fields.Integer(required=True, readonly=True)
    location_snapshot_id = fields.Integer(required=True, readonly=True)
    captured_by_uid = fields.Integer(required=True, readonly=True)
    captured_at = fields.Datetime(required=True, readonly=True)
    required_snapshot = fields.Char(required=True, readonly=True)
    _unique_requirement = models.Constraint(
        'UNIQUE(requirement_snapshot_id)', 'Für diesen Bedarf besteht bereits ein Lagerplanungsnachweis.')

    @api.model_create_multi
    def create(self, vals_list):
        raise AccessError('Lagerplanungsnachweise werden ausschließlich systemseitig angelegt.')

    def write(self, vals):
        raise AccessError('Lagerplanungsnachweise sind unveränderlich.')

    @api.ondelete(at_uninstall=False)
    def _unlink_scope_binding(self):
        raise AccessError('Lagerplanungsnachweise dürfen nicht gelöscht werden.')

    @api.model
    def _sab_capture_scope_candidate(self, requirement, warehouse):
        """Capture an explicit choice once; never allocate or change a requirement.

        Not called by operational paths. Snapshot evidence is not proof of
        complete ledger visibility or serialization with stock/order writes.
        A future consumer must revalidate under a shared transaction lock.
        """
        if (requirement._name != 'sab.purchase.requirement'
                or warehouse._name != 'stock.warehouse'
                or requirement.env != self.env or warehouse.env != self.env):
            raise ValidationError('Ungültiger Lagerplanungskontext.')
        requirement.ensure_one()
        warehouse.ensure_one()
        if not (self.env.is_superuser() or self.env.user.has_group('sab_project.group_sab_purchasing')):
            raise AccessError('Nur der Einkauf darf einen Lagerplanungsnachweis anlegen.')
        requirement.check_access('write')
        try:
            candidate = resolve_unbound_requirement_scope(requirement, warehouse)
            values = binding_values(candidate, warehouse.lot_stock_id.id, self.env.uid)
        except ValueError as error:
            raise ValidationError(str(error)) from error
        values['captured_at'] = fields.Datetime.now()
        # Elevation is limited to the private immutable evidence table. All
        # business-record reads and the eligibility checks use the caller.
        store = self.with_context({}).sudo()
        if store.search_count([('requirement_snapshot_id', '=', requirement.id)]):
            raise ValidationError('Für diesen Bedarf besteht bereits ein Lagerplanungsnachweis.')
        return super(SabMinimumStockScopeBinding, store).create(values).id


_SCOPE_SNAPSHOT_FIELDS = (
    'company_snapshot_id', 'warehouse_snapshot_id', 'product_snapshot_id',
    'uom_snapshot_id', 'requirement_snapshot_id', 'incoming_type_snapshot_id',
    'location_snapshot_id', 'required_snapshot',
)


def revision_values(previous, candidate, location_id, uid, binding_id,
                    current_revision, expected_revision, reason):
    """Append-only evidence; the expected revision prevents stale choices."""
    if type(binding_id) is not int or binding_id <= 0:
        raise ValueError('Invalid initial binding')
    if (type(current_revision) is not int or current_revision < 0
            or type(expected_revision) is not int or expected_revision != current_revision):
        raise ValueError('Lagerplanungsnachweis wurde zwischenzeitlich geändert.')
    if not isinstance(reason, str) or not reason.strip() or len(reason.strip()) > 1000:
        raise ValueError('Eine Änderungsbegründung (maximal 1000 Zeichen) ist erforderlich.')
    values = binding_values(candidate, location_id, uid)
    if any(previous[key] != values[key] for key in ('company_snapshot_id', 'requirement_snapshot_id')):
        raise ValueError('Firma und Bedarf des Lagerplanungsnachweises sind unveränderlich.')
    if all(previous[key] == values[key] for key in _SCOPE_SNAPSHOT_FIELDS):
        raise ValueError('Keine Änderung des Lagerplanungsnachweises.')
    return dict(values, binding_snapshot_id=binding_id, revision_no=current_revision + 1,
                reason=reason.strip())


class SabMinimumStockScopeRevision(models.Model):
    _name = 'sab.minimum.stock.scope.revision'
    _description = 'SAB-P Lagerplanung – Änderungsnachweis'
    _order = 'revision_no desc, id desc'

    binding_snapshot_id = fields.Integer(required=True, readonly=True, index=True)
    revision_no = fields.Integer(required=True, readonly=True)
    reason = fields.Char(required=True, readonly=True)
    company_snapshot_id = fields.Integer(required=True, readonly=True)
    warehouse_snapshot_id = fields.Integer(required=True, readonly=True)
    product_snapshot_id = fields.Integer(required=True, readonly=True)
    uom_snapshot_id = fields.Integer(required=True, readonly=True)
    requirement_snapshot_id = fields.Integer(required=True, readonly=True, index=True)
    incoming_type_snapshot_id = fields.Integer(required=True, readonly=True)
    location_snapshot_id = fields.Integer(required=True, readonly=True)
    captured_by_uid = fields.Integer(required=True, readonly=True)
    captured_at = fields.Datetime(required=True, readonly=True)
    required_snapshot = fields.Char(required=True, readonly=True)
    _unique_revision = models.Constraint(
        'UNIQUE(binding_snapshot_id, revision_no)', 'Diese Lagerplanungsrevision existiert bereits.')

    @api.model_create_multi
    def create(self, vals_list):
        raise AccessError('Lagerplanungsrevisionen werden ausschließlich systemseitig angelegt.')

    def write(self, vals):
        raise AccessError('Lagerplanungsrevisionen sind unveränderlich.')

    @api.ondelete(at_uninstall=False)
    def _unlink_scope_revision(self):
        raise AccessError('Lagerplanungsrevisionen dürfen nicht gelöscht werden.')

    @api.model
    def _sab_revise_scope_candidate(self, requirement, warehouse, expected_revision, reason):
        """Private append-only planning evidence, not an operational allocation.

        The unique revision number rejects concurrent append attempts. It does
        not serialize business-record or stock changes with this evidence.
        """
        if (requirement._name != 'sab.purchase.requirement'
                or warehouse._name != 'stock.warehouse'
                or requirement.env != self.env or warehouse.env != self.env):
            raise ValidationError('Ungültiger Lagerplanungskontext.')
        requirement.ensure_one()
        warehouse.ensure_one()
        if not (self.env.is_superuser() or self.env.user.has_group('sab_project.group_sab_purchasing')):
            raise AccessError('Nur der Einkauf darf einen Lagerplanungsnachweis ändern.')
        requirement.check_access('write')
        try:
            candidate = resolve_unbound_requirement_scope(requirement, warehouse)
            # Elevation only for the two private evidence tables.
            binding = self.env['sab.minimum.stock.scope.binding'].with_context({}).sudo().search([
                ('requirement_snapshot_id', '=', requirement.id),
            ], limit=1)
            if not binding or binding.company_snapshot_id != candidate.scope.company_id:
                raise ValueError('Kein Lagerplanungsnachweis in der Auftragsfirma vorhanden.')
            store = self.with_context({}).sudo()
            latest = store.search([('binding_snapshot_id', '=', binding.id)],
                                  order='revision_no desc', limit=1)
            previous = latest or binding
            values = revision_values(
                {key: previous[key] for key in _SCOPE_SNAPSHOT_FIELDS},
                candidate, warehouse.lot_stock_id.id, self.env.uid, binding.id,
                latest.revision_no if latest else 0, expected_revision, reason,
            )
        except ValueError as error:
            raise ValidationError(str(error)) from error
        values['captured_at'] = fields.Datetime.now()
        return super(SabMinimumStockScopeRevision, store).create(values).id
