"""Private read-only discovery of the current explicit demand set.

A diagnostic only: a complete requirement search is not proof of complete
stock/receipt/ledger evidence or of a shared transaction boundary.
"""


def collect_scope_requirements(warehouse, product, *, access_error, validation_error,
                               read_current):
    """Discover mandatory active requirements, never accept a UI selection.

    Privileged reads are confined to a count and private evidence tables.
    No hidden business records or counts are returned to the caller.
    Other warehouses are excluded only after their current evidence validates.
    """
    warehouse.ensure_one()
    product.ensure_one()
    env = warehouse.env
    if product.env is not env:
        raise validation_error('Uneinheitlicher Lagerplanungskontext.')
    if not (env.is_superuser() or env.user.has_group('sab_project.group_sab_purchasing')):
        raise access_error('Nur der Einkauf darf den Bedarfsumfang prüfen.')
    warehouse.check_access('read')
    product.check_access('read')
    company = warehouse.company_id
    company.check_access('read')
    if not company or company.id not in env.companies.ids:
        raise access_error('Lagerfirma ist nicht freigegeben.')
    if product.company_id and product.company_id.id != company.id:
        raise validation_error('Artikel gehört zu einer anderen Firma.')
    domain = [('odoo_product_id', '=', product.id), ('optional', '=', False),
              ('state', 'in', ('open', 'ordered')),
              '|', ('order_id.company_id', '=', company.id), ('order_id', '=', False)]
    model = env['sab.purchase.requirement'].with_context(active_test=False)
    visible = model.search(domain, order='id')
    if len(visible) != model.sudo().search_count(domain):
        raise access_error('Der vollständige Bedarfsumfang ist nicht prüfbar.')
    binding_store = env['sab.minimum.stock.scope.binding'].with_context({}).sudo()
    revision_store = env['sab.minimum.stock.scope.revision'].with_context({}).sudo()
    selected = []
    for identity in visible.ids:
        requirement = env['sab.purchase.requirement'].browse(identity)
        requirement.check_access('write')
        binding = binding_store.search([('requirement_snapshot_id', '=', identity),
                                        ('company_snapshot_id', '=', company.id)], limit=1)
        if not binding:
            raise validation_error('Nicht alle aktiven Bedarfe haben einen Lagerplanungsnachweis.')
        latest = revision_store.search([('binding_snapshot_id', '=', binding.id)],
                                       order='revision_no desc', limit=1)
        revision = latest.revision_no if latest else 0
        current = read_current(requirement, revision)
        scope = current.candidate.scope
        if (scope.company_id != company.id or scope.product_id != product.id
                or scope.uom_id != product.uom_id.id):
            raise validation_error('Widersprüchlicher Bedarfsumfang.')
        if scope.warehouse_id == warehouse.id:
            selected.append((requirement, revision))
    return tuple(selected)


def read_discovered_physical_deficit(warehouse, product):
    """Compose discovery and the existing diagnostic without changing stock."""
    from odoo.exceptions import AccessError, ValidationError
    from .sab_minimum_stock_scope_current import read_current_requirement_scope
    from .sab_minimum_stock_physical_deficit import read_scoped_physical_deficit

    requirements = collect_scope_requirements(
        warehouse, product, access_error=AccessError, validation_error=ValidationError,
        read_current=read_current_requirement_scope,
    )
    if not requirements:
        raise ValidationError('Keine prüfbaren Bedarfe im ausgewählten Lager.')
    return read_scoped_physical_deficit(warehouse, product, requirements)
