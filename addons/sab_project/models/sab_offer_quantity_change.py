"""Contract quantities stay on the original quotation line in its working copy."""
from contextvars import ContextVar
from math import isfinite

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError

from .sab_purchase_ntg_calculation import _exact_ntg_quantity, _same_material_component_quantity


_QUANTITY_WRITE = ContextVar('sab_project_quantity_write', default=False)
_BINDING = {'sab_increase_material_id', 'sab_increase_material_qty'}


def _material_ratio(base, product, unit):
    if base.component_snapshot_ids:
        return _same_material_component_quantity(base.component_snapshot_ids, product, unit, 'quantity_per_unit')
    if base.odoo_product_id and base.odoo_product_id == product:
        return 1.0
    raise ValidationError(_('Der Artikel weicht von der angebotenen Position ab. Bitte die Zuordnung prüfen.'))


class QuantityMaterial(models.Model):
    _inherit = 'sab.project.bom.line'

    def _sab_quantity_eligible(self):
        # Expose only eligibility to the matrix, never the underlying sales data.
        self.ensure_one()
        source = self.sudo()
        base = source.sab_source_calculation_line_id
        if (not base or base.parent_section_id or base.line_type != 'item'
                or base.order_id != source.bom_id.order_id or base.parent_cabinet_id != source.bom_id.cabinet_line_id
                or base.unit_recommended_net_price <= 0):
            return False
        try:
            _material_ratio(base, source.odoo_product_id or source.product_id.odoo_product_id, source.unit)
        except ValidationError:
            return False
        return True

    def _sab_approved_quantity_materials(self):
        if not self:
            return self
        return self.env['sab.offer.calculation.line'].sudo().search([
            ('sab_increase_material_id', 'in', self.ids),
            ('order_id.sab_purchase_ntg_approved_at', '!=', False),
        ]).sab_increase_material_id.with_env(self.env)

    def _sab_apply_controlled_values(self, values):
        if self._sab_approved_quantity_materials():
            raise ValidationError(_('Diese Massenmehrung ist bereits vom Kunden beauftragt. Bitte kaufmännisch klären.'))
        return super()._sab_apply_controlled_values(values)


def _quantity_target(package, material, origin):
    """Use the precise released BOM trace, never a search by product name."""
    cabinet = material.source_cabinet_bom_id
    source = material.source_cabinet_line_id
    base = source.sab_source_calculation_line_id
    product = material.odoo_product_id or material.product_id.odoo_product_id
    if (not origin or package.bom_scope != 'procurement' or package.order_id != origin
            or material.bom_id != package or cabinet not in package.source_cabinet_bom_ids
            or cabinet.order_id != origin or cabinet.bom_scope != 'cabinet'
            or source.bom_id != cabinet or material.optional or source.optional
            or material.sab_material_removed or source.sab_material_removed
            or not product or (source.odoo_product_id or source.product_id.odoo_product_id) != product
            or source.unit != material.unit or not base or base.order_id != origin
            or base.line_type != 'item' or base.parent_section_id
            or not cabinet.cabinet_line_id or base.parent_cabinet_id != cabinet.cabinet_line_id):
        raise ValidationError(_('Keine eindeutige Angebotsposition im zugehörigen Verteiler. Bitte die Zuordnung prüfen.'))
    return base, _material_ratio(base, product, material.unit), product


class OfferQuantityChange(models.Model):
    _inherit = 'sab.offer.calculation.line'

    sab_increase_material_id = fields.Many2one('sab.project.bom.line',
        string='Material der Massenmehrung', index=True, readonly=True, copy=False, ondelete='restrict')
    sab_increase_material_qty = fields.Float(string='Weiterberechnete Mehrmenge', digits=(16, 3),
        readonly=True, copy=False)

    @api.model_create_multi
    def create(self, vals_list):
        if (any(vals.get(key) for vals in vals_list for key in _BINDING)
                or any(self.env.context.get('default_' + key) for key in _BINDING)):
            raise AccessError(_('Massenmehrungen werden ausschließlich über die Materialmatrix übernommen.'))
        return super().create(vals_list)

    def write(self, vals):
        if not _QUANTITY_WRITE.get() and (_BINDING.intersection(vals) or (
                {'quantity', 'order_id', 'line_type', 'is_ntg', 'calculation_item_id',
                 'odoo_product_id', 'parent_cabinet_id', 'parent_section_id'}.intersection(vals)
                and self.filtered('sab_increase_material_id'))):
            raise AccessError(_('Die Massenmehrung bitte in der Materialmatrix ändern.'))
        return super().write(vals)


class OfferQuantityPackage(models.Model):
    _inherit = 'sab.project.bom'

    def _sab_add_offer_quantity(self, line, extra_qty):
        """Called only under the technical or buyer matrix lock after explicit choice."""
        self.ensure_one()
        line.ensure_one()
        origin = self._sab_purchase_workflow_order().sudo()
        if line.bom_id != self or not isfinite(extra_qty) or not extra_qty:
            raise ValidationError(_('Ungültige Materialänderung.'))
        material = line.sudo()
        existing = origin.sab_purchase_ntg_review_ids.sab_calculation_line_ids.filtered(
            lambda row: row.sab_increase_material_id == material and row.order_id.state != 'cancel')
        if existing and (len(existing) != 1 or existing.order_id != origin.sab_purchase_ntg_open_review_id
                         or existing.order_id.sab_purchase_ntg_approved_at):
            raise ValidationError(_('Die Massenmehrung wurde bereits beauftragt. Bitte zuerst kaufmännisch klären.'))
        if extra_qty < 0 and not existing:
            return
        base, ratio, product = _quantity_target(self.sudo(), material, origin)
        revision = self.env['sab.native.stock.extra']._sab_purchase_ntg_review_for_extra(
            self, line.source_cabinet_bom_id, origin)
        copy = revision.sab_calculation_line_ids.filtered(lambda row: row.sab_purchase_ntg_origin_line_id == base)
        if (len(copy) != 1 or (copy.sab_increase_material_id and copy != existing)
                or (not existing and copy.quantity != base.quantity)):
            raise ValidationError(_('Die kopierte Angebotsposition ist nicht eindeutig oder wurde bereits verändert.'))
        # A reduction removes unbilled surplus before it touches the customer share.
        added = round(copy.sab_increase_material_qty + extra_qty, 3)
        if extra_qty < 0:
            added = max(0, min(copy.sab_increase_material_qty,
                               round(material.quantity + extra_qty - base.quantity * ratio, 3)))
        units = _exact_ntg_quantity(added, ratio) if added else 0
        token = _QUANTITY_WRITE.set(True)
        try:
            copy.write({'quantity': round(base.quantity + units, 3),
                        'sab_increase_material_id': material.id if added else False,
                        'sab_increase_material_qty': added})
        finally:
            _QUANTITY_WRITE.reset(token)
        if added:
            revision._sab_quantity_entries()


class OfferQuantityReview(models.Model):
    _inherit = 'sale.order'

    def _sab_quantity_entries(self):
        """The document shows the new quantity. Commercial evidence covers only the difference."""
        self.ensure_one()
        entries = []
        for row in self.sab_calculation_line_ids.filtered('sab_increase_material_id').sorted('id'):
            material = row.sab_increase_material_id
            cabinet = material.source_cabinet_bom_id
            base, ratio, product = _quantity_target(material.bom_id, material, self.sab_revision_of_id)
            added = row.sab_increase_material_qty
            units = _exact_ntg_quantity(added, ratio)
            unit_vk = base.unit_recommended_net_price
            if (not self.sab_purchase_ntg_review or row.sab_purchase_ntg_origin_line_id != base
                    or row.parent_cabinet_id.sab_purchase_ntg_origin_line_id != base.parent_cabinet_id
                    or row.parent_section_id or row.sab_purchase_ntg_material_line_id
                    or any(row[key] != base[key] for key in ('description', 'line_type', 'lv_position',
                        'schematic_reference', 'is_ntg', 'odoo_product_id', 'calculation_item_id',
                        'unit_recommended_net_price', 'unit_total_minutes'))
                    or not isfinite(unit_vk) or unit_vk <= 0 or not isfinite(material.quantity)
                    or material.quantity != material.source_cabinet_line_id.quantity
                    or material.quantity + 1e-8 < base.quantity * ratio + added
                    or row.quantity != round(base.quantity + units, 3)
                    or self.currency_id.compare_amounts(row.recommended_net_price, row.quantity * unit_vk)):
                raise ValidationError(_('Massenmehrung, Verteiler oder vereinbarter Stückpreis stimmen nicht überein.'))
            net = self.currency_id.round(units * unit_vk)
            if net <= 0 or self.currency_id.compare_amounts(
                    net, row.recommended_net_price - base.recommended_net_price):
                raise ValidationError(_('Der gerundete Mehrpreis weicht von der Angebotsdifferenz ab. Bitte die Mengenaufteilung prüfen.'))
            entries.append(dict(kind='quantity', material_id=material.id, calculation_line_id=row.id,
                cabinet_id=cabinet.id, cabinet_origin_id=cabinet.cabinet_line_id.id, product_id=product.id,
                lv_position=_('Mehrmenge %s · %s') % (len(entries) + 1, base.lv_position or cabinet.cabinet_line_id.description),
                description=row.description, quantity=units, base_quantity=base.quantity,
                material_quantity=added, material_unit=material.unit,
                unit_ek=(material.sab_ntg_purchase_basis or {}).get('unit_purchase_price', material.unit_purchase_price),
                unit_vk=unit_vk, net=net, minutes_per_unit=row.unit_total_minutes))
        return entries
