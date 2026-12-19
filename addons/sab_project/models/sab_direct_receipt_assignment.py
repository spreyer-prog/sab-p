"""Validate the existing single-requirement purchase allocation, never infer it."""


def check_direct_receipt_assignment(move):
    line = move.purchase_line_id
    requirement = line.sab_purchase_requirement_id if line else False
    actual = (move.sab_purchase_requirement_id, move.sab_project_id,
              move.sab_procurement_bom_id, move.sab_source_cabinet_bom_id)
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
