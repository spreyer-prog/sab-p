"""Validate native movements against their actual commercial allocations."""
from math import isfinite


def check_direct_receipt_assignment(move):
    line = move.purchase_line_id
    requirement = line.sab_purchase_requirement_id if line else False
    actual = (move.sab_purchase_requirement_id, move.sab_project_id,
              move.sab_procurement_bom_id, move.sab_source_cabinet_bom_id)
    if line and getattr(line, 'sab_material_allocation_grouped', False) is True:
        # A mixed line's primary requirement is not the source of every move.
        # A blank assignment is legal only for the explicit free-stock share.
        requirement = move.sab_purchase_requirement_id
        if (not line.order_id.sab_is_suite_order
                or line.order_id.company_id != move.company_id
                or line.product_id != move.product_id
                or move.product_uom != line.product_uom_id
                or (requirement and requirement not in line._sab_material_requirements())
                or (not requirement and not line._sab_material_stock_article())):
            raise ValueError('Die Bewegung gehört zu keiner Materialzuordnung der Sammelposition.')
    if not requirement and not any(actual):
        # Ordinary or explicitly free-stock receipt; its own rules still apply.
        return
    if (not line or not requirement
            or requirement.odoo_purchase_line_id != line
            or not line.order_id.sab_is_suite_order
            or line.order_id.company_id != move.company_id
            or line.product_id != move.product_id
            or requirement.odoo_product_id != move.product_id
            or actual != (requirement, requirement.project_id,
                          requirement.bom_id, requirement.source_cabinet_bom_id)):
        raise ValueError('Materialzuordnung des Wareneingangs stimmt nicht mit der Bestellposition überein. Bitte Zuordnung prüfen.')


def grouped_receipt_gaps(line):
    """Uncovered direct demand by source, including confirmed supplier returns.

    Grouping is restricted to the product stock unit and one direct warehouse.
    Keep the allocation order stable, with project demand before free stock.
    Never redistribute one source's delivered or already pending quantities.
    """
    unit = line.product_id.uom_id
    order = line.order_id
    warehouse = order.picking_type_id.warehouse_id
    supplier = order.partner_id.property_stock_supplier
    if (not line.sab_material_allocation_grouped or not line.sab_material_allocation_tracked
            or not unit or unit != line.product_uom_id or not warehouse
            or warehouse.reception_steps != 'one_step' or order.dest_address_id
            or order.picking_type_id.code != 'incoming' or supplier.usage != 'supplier'
            or order.picking_type_id.default_location_dest_id != warehouse.lot_stock_id
            or line.move_dest_ids or not isfinite(unit.rounding) or unit.rounding <= 0):
        raise ValueError('Sammelposition benötigt einen direkten Wareneingang in Lagereinheit.')

    def steps(value):
        if not isfinite(value) or value < 0:
            raise ValueError('Unzulässige Menge der Materialzuordnung.')
        count = round(value / unit.rounding)
        if ((value and not count) or abs(count * unit.rounding - value)
                > min(unit.rounding * 1e-7, max(1e-9, value * 1e-12))):
            raise ValueError('Die Teilmenge passt nicht zur Lagereinheit.')
        return count

    remaining = {}
    rows = sorted(line._sab_allocation_rows(), key=lambda row: (not row.requirement_id, row.id))
    for row in rows:
        key = row.requirement_id.id or False
        if (key in remaining or bool(row.requirement_id) == bool(row.stock_article_id)
                or row.product_id != line.product_id or row.uom_id != unit
                or row.purchase_line_id != line or row.quantity <= 0):
            raise ValueError('Die Materialquellen der Sammelposition sind nicht eindeutig.')
        remaining[key] = steps(row.quantity)
    if len(remaining) < 2 or sum(remaining.values()) != steps(line.product_qty):
        raise ValueError('Zugeordnete Teilmengen stimmen nicht mit der Bestellmenge überein.')

    for move in line.move_ids:
        if move.state == 'cancel':
            continue
        key = move.sab_purchase_requirement_id.id or False
        if (key not in remaining or move.purchase_line_id != line or move.product_uom != unit
                or move.company_id != order.company_id or move.product_id != line.product_id):
            raise ValueError('Abweichende Lagerbewegung einer Sammelposition.')
        origin = move.origin_returned_move_id
        if origin:
            if (move.state != 'done' or not move.to_refund or origin.state != 'done'
                    or origin.origin_returned_move_id or origin.purchase_line_id != line
                    or origin.sab_purchase_requirement_id != move.sab_purchase_requirement_id
                    or move.location_id != warehouse.lot_stock_id or move.location_dest_id != supplier):
                raise ValueError('Retourenherkunft oder Mengenwirkung der Sammelposition ist unklar.')
            remaining[key] += steps(move.quantity)
        else:
            if move.location_id != supplier or move.location_dest_id != warehouse.lot_stock_id:
                raise ValueError('Abweichender Lagerweg einer Sammelposition.')
            remaining[key] -= steps(move.quantity if move.state == 'done' else move.product_uom_qty)

    if any(value < 0 for value in remaining.values()):
        raise ValueError('Offene und gelieferte Mengen überschreiten eine Materialzuordnung.')
    return [(row.requirement_id.with_env(line.env), unit.round(remaining[row.requirement_id.id or False] * unit.rounding))
            for row in rows if remaining[row.requirement_id.id or False]]
