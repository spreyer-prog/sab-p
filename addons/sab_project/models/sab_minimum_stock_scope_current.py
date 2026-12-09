"""Read-only validation of the latest explicit planning scope.

This is snapshot evidence, NOT a reservation or ordering authorization. A
shared lock covering the business records and stock/order writes is still
required before operational use.
"""
from typing import NamedTuple


class CurrentScope(NamedTuple):
    candidate: object
    revision: int
    binding_id: int


def check_current_snapshot(snapshot, live, current_revision, expected_revision):
    """Reject stale choices and any change to the actual scope/quantity."""
    if (type(current_revision) is not int or current_revision < 0
            or type(expected_revision) is not int or expected_revision != current_revision):
        raise ValueError('Lagerplanungsnachweis wurde zwischenzeitlich geändert.')
    fields = ('company_snapshot_id', 'warehouse_snapshot_id', 'product_snapshot_id',
              'uom_snapshot_id', 'requirement_snapshot_id', 'incoming_type_snapshot_id',
              'location_snapshot_id', 'required_snapshot')
    for key in fields:
        if key not in snapshot or key not in live or snapshot[key] != live[key]:
            raise ValueError('Lagerplanungsnachweis ist nicht mehr aktuell: ' + key)


def read_current_requirement_scope(requirement, expected_revision):
    """Re-read the saved warehouse, then validate the live unbound need.

    Never accept a warehouse or evidence record supplied by the caller.
    Only the private evidence tables are read with elevated privileges.
    The result is limited to the caller's transaction snapshot; changes in
    concurrent transactions or an ABA change of business data are not ruled out.
    """
    from odoo.exceptions import AccessError, ValidationError
    from .sab_minimum_stock_requirement_scope import resolve_unbound_requirement_scope
    from .sab_minimum_stock_scope_binding import binding_values, _SCOPE_SNAPSHOT_FIELDS

    if requirement._name != 'sab.purchase.requirement':
        raise ValidationError('Ungültiger Lagerplanungskontext.')
    requirement.ensure_one()
    env = requirement.env
    if not (env.is_superuser() or env.user.has_group('sab_project.group_sab_purchasing')):
        raise AccessError('Nur der Einkauf darf den Lagerplanungsnachweis prüfen.')
    requirement.check_access('write')
    order = requirement.order_id
    if not order:
        raise ValidationError('Kundenauftrag fehlt.')
    order.check_access('read')
    company = order.company_id
    company.check_access('read')
    if not company or company.id not in env.companies.ids:
        raise AccessError('Auftragsfirma ist nicht freigegeben.')
    binding = env['sab.minimum.stock.scope.binding'].with_context({}).sudo().search([
        ('requirement_snapshot_id', '=', requirement.id),
        ('company_snapshot_id', '=', company.id),
    ], limit=1)
    if not binding:
        raise ValidationError('Kein Lagerplanungsnachweis in der Auftragsfirma vorhanden.')
    latest = env['sab.minimum.stock.scope.revision'].with_context({}).sudo().search([
        ('binding_snapshot_id', '=', binding.id),
    ], order='revision_no desc', limit=1)
    evidence = latest or binding
    revision = latest.revision_no if latest else 0
    if (evidence.company_snapshot_id != company.id
            or evidence.requirement_snapshot_id != requirement.id
            or (latest and revision <= 0)):
        raise ValidationError('Widersprüchlicher Lagerplanungsnachweis.')
    # Resolve using caller rights, not the elevated evidence environment.
    warehouse = env['stock.warehouse'].browse(evidence.warehouse_snapshot_id).exists()
    try:
        candidate = resolve_unbound_requirement_scope(requirement, warehouse)
        live = binding_values(candidate, warehouse.lot_stock_id.id, env.uid)
        check_current_snapshot({key: evidence[key] for key in _SCOPE_SNAPSHOT_FIELDS},
                               live, revision, expected_revision)
    except ValueError as error:
        raise ValidationError(str(error)) from error
    return CurrentScope(candidate, revision, binding.id)
