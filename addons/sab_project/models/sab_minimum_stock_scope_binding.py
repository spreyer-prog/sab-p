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
