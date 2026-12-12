"""Keep native purchase material identity and requirement-unit display coherent."""
from odoo import api, fields, models, _
from odoo.exceptions import ValidationError

from .sab_odoo_purchase_project_status import _native_requirement_quantities


def _assert_bound_material_line(line):
    requirement = line.sab_purchase_requirement_id
    if not requirement:
        return
    if line.display_type or not line.product_id or line.product_id != requirement.odoo_product_id:
        raise ValidationError(_(
            "Die Bestellposition gehört nicht zum Artikel des Materialbedarfs. "
            "Bitte den Artikel in der Materialbearbeitung ändern, nicht die "
            "bestehende Bestellzuordnung überschreiben."
        ))
    requirement._sab_check_stock_uoms(line.product_uom_id, line.product_id.uom_id)


def _requirement_display_quantities(requirement):
    line = requirement.odoo_purchase_line_id
    if not line or line.order_id.state == 'cancel':
        return 0.0, 0.0, False
    try:
        if line.sab_purchase_requirement_id != requirement:
            raise ValidationError(_("Die Bestellposition hat keine eindeutige Materialzuordnung."))
        _assert_bound_material_line(line)
        ordered, received = _native_requirement_quantities(requirement, line)
    except ValidationError as error:
        # A historical inconsistent link must remain inspectable. Do not
        # repair it, count it as valid zero, or prevent opening the record.
        return 0.0, 0.0, str(error)
    return ordered, received, False


class PurchaseOrderLineSabMaterialValidation(models.Model):
    _inherit = 'purchase.order.line'

    @api.constrains('sab_purchase_requirement_id', 'product_id', 'product_uom_id', 'display_type')
    def _sab_check_bound_material_line(self):
        for line in self:
            _assert_bound_material_line(line)


class PurchaseOrderSabMaterialValidation(models.Model):
    _inherit = 'purchase.order'

    def _sab_check_nonempty_purchase(self):
        result = super()._sab_check_nonempty_purchase()
        for order in self:
            order.order_line._sab_check_bound_material_line()
        return result


class SabPurchaseRequirementNativeDisplay(models.Model):
    _inherit = 'sab.purchase.requirement'

    sab_native_ordered_requirement_qty = fields.Float(
        string='Bestellt (Bedarfseinheit)', digits='Product Unit',
        compute='_compute_sab_native_display_quantities')
    sab_native_received_requirement_qty = fields.Float(
        string='Geliefert (Bedarfseinheit)', digits='Product Unit',
        compute='_compute_sab_native_display_quantities')
    sab_native_quantity_issue = fields.Char(
        string='Artikel-/Einheitenprüfung', compute='_compute_sab_native_display_quantities')
    sab_native_purchase_uom_id = fields.Many2one(
        related='odoo_purchase_line_id.product_uom_id', string='Bestelleinheit', readonly=True)

    @api.depends(
        'unit', 'odoo_product_id', 'odoo_purchase_line_id',
        'odoo_purchase_line_id.order_id.state', 'odoo_purchase_line_id.product_id',
        'odoo_purchase_line_id.product_id.uom_id', 'odoo_purchase_line_id.product_uom_id',
        'odoo_purchase_line_id.product_uom_id.factor', 'odoo_purchase_line_id.product_qty',
        'odoo_purchase_line_id.qty_received', 'odoo_purchase_line_id.qty_received_method',
        'odoo_purchase_line_id.move_ids.state', 'odoo_purchase_line_id.move_ids.quantity',
        'odoo_purchase_line_id.move_ids.product_uom', 'odoo_purchase_line_id.move_ids.product_uom.factor',
        'odoo_purchase_line_id.move_ids.to_refund', 'odoo_purchase_line_id.move_ids.origin_returned_move_id',
        'odoo_purchase_line_id.move_ids.location_id.usage', 'odoo_purchase_line_id.move_ids.location_dest_id.usage',
    )
    def _compute_sab_native_display_quantities(self):
        for requirement in self:
            ordered, received, issue = _requirement_display_quantities(requirement)
            requirement.sab_native_ordered_requirement_qty = ordered
            requirement.sab_native_received_requirement_qty = received
            requirement.sab_native_quantity_issue = issue
