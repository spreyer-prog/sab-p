"""Read existing allocation details for the matrix; never create demand or orders."""
from collections import defaultdict
from decimal import Decimal
from math import isclose
from markupsafe import Markup

from .sab_material_logic import material_key, number


UNKNOWN = 'Nicht erfasst'


def procurement_cells(current_ids, details, optional=False):
    """Keep every distinct supplier and order/date pair, including missing data."""
    if not current_ids:
        return ['–'] * 5
    rows = [details.get(line_id, {}) for line_id in current_ids]

    def texts(key):
        values = set()
        for row in rows:
            entries = row.get(key)
            if entries is None:
                values.add(UNKNOWN)
            else:
                values.update(entries)
        return '; '.join(sorted(values)) or '–'

    refs = set()
    unknown_orders = False
    for row in rows:
        pairs = row.get('orders')
        if pairs is None or row.get('orders_incomplete'):
            unknown_orders = True
        if pairs is not None:
            refs.update(pairs)
    orders = sorted({name for name, date in refs})
    dates = ['%s: %s' % (name, date or UNKNOWN) for name, date in sorted(refs)]
    if unknown_orders:
        orders.append(UNKNOWN)
        dates.append(UNKNOWN)
    shortages = [row.get('shortage') for row in rows]
    if any(row.get('quantity_issue') for row in rows):
        shortage = 'Mengenprüfung erforderlich'
    elif optional and all(value is None for value in shortages):
        shortage = 'Nicht disponiert'
    elif any(value is None for value in shortages):
        shortage = UNKNOWN
    else:
        value = sum((Decimal(str(number(x))) for x in shortages), Decimal(0))
        shortage = format(value.normalize(), 'f')
    return [texts('article_numbers'), texts('suppliers'), '; '.join(dates) or '–',
            shortage, '; '.join(orders) or '–']


def _supplier_status(record, product, supplier_product, cache):
    """Use the purchasing selector's actual eligibility rule, without writes."""
    if not supplier_product:
        return 'missing'
    from odoo.exceptions import AccessError
    try:
        company = record.bom_id._sab_purchase_workflow_order().company_id
        if not product or not company or company not in record.env.companies:
            return 'unknown'
        key = (product.id, company.id)
    except AccessError:
        return 'unknown'
    if key not in cache:
        try:
            candidates = record.env['sab.supplier.assignment.wizard']._candidates(product, company)
            cache[key] = set(candidates.ids)
        except AccessError:
            cache[key] = None
    eligible = cache[key]
    return 'unknown' if eligible is None else 'valid' if supplier_product.id in eligible else 'invalid'


def supplier_cell_action(value, current_ids, procurement):
    """Preserve supplier names and make unresolved assignments actionable."""
    states = {state for line_id in current_ids
              for state in procurement.get(line_id, {}).get('supplier_statuses', ())}
    labels = []
    if 'missing' in states:
        labels.append('Lieferant zuordnen')
    if 'invalid' in states:
        labels.append('Lieferant nicht auswählbar – prüfen')
    if 'unknown' in states:
        labels.append('Gültigkeit nicht erfasst')
    return Markup('%s<br/><strong>%s</strong>') % (value, ' / '.join(labels)) if labels else value


def collect_procurement_details(lines, allocation_lines, *, cabinet_view=False):
    """Map exact live line identities to their existing procurement requirements.

    An uncreated, hidden, duplicated or mismatching requirement is not zero
    shortage. Do not infer demand or order links by article text. No sudo.
    """
    from odoo.exceptions import AccessError, ValidationError

    by_source = defaultdict(list)
    by_allocation = defaultdict(list)
    accessible = True
    try:
        allocation_lines.check_access('read')
        for allocation in allocation_lines:
            if not allocation.sab_material_removed:
                source_id = allocation.source_cabinet_line_id.id if cabinet_view else allocation.id
                by_source[source_id].append(allocation)
        requirements = allocation_lines.mapped('bom_id.purchase_requirement_ids')
        requirements.check_access('read')
        for req in requirements:
            if req.state != 'cancel':
                by_allocation[req.bom_line_id.id].append(req)
    except AccessError:
        accessible = False

    result = {}
    supplier_cache = {}
    for line in lines:
        if line.sab_material_removed:
            continue
        detail = {'article_numbers': None, 'suppliers': None, 'orders': None, 'shortage': None}
        result[line.id] = detail
        try:
            product = line.odoo_product_id or line.product_id.odoo_product_id
            code = ((product.default_code or product.sab_manufacturer_article_number) if product
                    else line.product_id.manufacturer_article_number)
            detail['article_numbers'] = [code or 'Nicht zugeordnet']
            supplier = line.supplier_product_id.supplier_id
            detail['suppliers'] = [supplier.name] if supplier else ['Nicht zugeordnet']
            detail['supplier_statuses'] = [_supplier_status(line, product, line.supplier_product_id, supplier_cache)]
        except AccessError:
            detail['supplier_statuses'] = ['unknown']
        # The article rule does not depend on access to purchasing demands.
        # Read the live product directly, without writing or elevating rights.
        try:
            signal_product = line.odoo_product_id or line.product_id.odoo_product_id
            if signal_product:
                signal_product.check_access('read')
                template = signal_product.product_tmpl_id
                template.check_access('read')
                signal = template.sab_purchase_signal
                detail['signal_rule'] = (
                    signal,
                    template.sab_purchase_max_quantity if signal == 'yellow' else None,
                    template.uom_id.name if signal == 'yellow' else '',
                )
        except AccessError:
            pass
        if not accessible:
            continue
        allocations = by_source.get(line.id, [])
        exact = bool(allocations)
        orders_incomplete = False
        covered = 0.0
        shortage = 0.0
        refs = set()
        suppliers = set()
        supplier_missing = False
        try:
            key = material_key(line._sab_material_row())
            if cabinet_view and line.bom_id.sab_handover_package_id and not allocations:
                orders_incomplete = True
            for allocation in allocations:
                reqs = by_allocation.get(allocation.id, [])
                if material_key(allocation._sab_material_row()) != key:
                    exact = False
                    orders_incomplete = True
                    continue
                if len(reqs) != 1:
                    exact = False
                    if len(reqs) > 1 or (not allocation.optional and
                            allocation.bom_id.purchase_release_state == 'released'):
                        orders_incomplete = True
                if len(reqs) == 1 and not isclose(reqs[0].quantity, allocation.quantity,
                                                  rel_tol=0, abs_tol=1e-6):
                    exact = False
                for req in reqs:
                    if req.bom_id != allocation.bom_id:
                        # Keep valid references from other cabinets, but never
                        # attribute foreign demand or shortage to this row.
                        exact = False
                        orders_incomplete = True
                        continue
                    supplier = req.supplier_id
                    status = _supplier_status(req, req.odoo_product_id, req.supplier_product_id, supplier_cache)
                    detail.setdefault('supplier_statuses', []).append(status)
                    if supplier:
                        suppliers.add(supplier.name)
                    else:
                        supplier_missing = True
                    native = req.odoo_purchase_line_id
                    if native:
                        native.check_access('read')
                        native.order_id.check_access('read')
                        if native.order_id.state != 'cancel':
                            try:
                                if (native.display_type or not native.product_id
                                        or (native.sab_purchase_requirement_id != req
                                            and not (getattr(native, 'sab_material_allocation_grouped', False) is True
                                                     and req in native._sab_material_requirements()))
                                        or native.product_id != req.odoo_product_id):
                                    raise ValidationError('Bestellzuordnung nicht eindeutig.')
                                req._sab_check_stock_uoms(native.product_uom_id, native.product_id.uom_id)
                                native._sab_check_current_material_identity()
                            except ValidationError:
                                # A stale link must not make a different article or
                                # incompatible quantity look ordered or covered.
                                # Keep other verified references in this matrix.
                                exact = False
                                orders_incomplete = True
                                continue
                            refs.add((native.order_id.name,
                                      str(native.date_planned.date()) if native.date_planned else ''))
                            if req.sab_native_quantity_issue:
                                # Keep the verified order/date, but do not claim
                                # a reliable shortage while its history is unclear.
                                exact = False
                                detail['quantity_issue'] = True
                    legacy = req.purchase_order_line_id
                    if legacy:
                        legacy.check_access('read')
                        legacy.order_id.check_access('read')
                        if legacy.order_id.state != 'cancel':
                            refs.add(('Alt: ' + legacy.order_id.name,
                                      str(legacy.expected_delivery_date or '')))
                    covered += req.quantity
                    shortage += req.shortage_quantity
            if suppliers or supplier_missing:
                if supplier_missing:
                    suppliers.add('Nicht zugeordnet')
                detail['suppliers'] = sorted(suppliers)
            detail['orders'] = sorted(refs)
            detail['orders_incomplete'] = orders_incomplete
            if exact and not line.optional and isclose(covered, line.quantity, rel_tol=0, abs_tol=1e-6):
                detail['shortage'] = shortage
        except AccessError:
            # Keep the existing matrix visible to a user lacking purchase access.
            # Never elevate or turn a restricted result into a zero.
            continue
    return result
