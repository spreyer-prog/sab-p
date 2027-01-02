"""Route directly quoted cabinet parts through production exactly once."""

from odoo import Command, _, models
from odoo.exceptions import ValidationError

from .sab_material_matrix_add import _matrix_add_unit


class CabinetComponent(models.Model):
    _inherit = "sab.offer.calculation.line"

    def _sab_direct_cabinet_part(self):
        self.ensure_one()
        return (self.line_type == "item" and self.parent_cabinet_id
                and self.parent_cabinet_id.order_id == self.order_id
                and self.order_id.sab_project_id and self.order_id.sab_calculation_source == "schematic"
                and not self.calculation_item_id and self.odoo_product_id.type == "consu"
                and not self.odoo_product_id.sab_is_montage_time)


class CabinetComponentSaleLine(models.Model):
    _inherit = "sale.order.line"

    def _prepare_invoice_line(self, **optional_values):
        values = super()._prepare_invoice_line(**optional_values)
        # A structured invoice has product lines, but no section headings.
        # Keep the quoted cabinet on its own billable rows, including approved NTGs.
        if (not self.sab_generated_from_calculation or self.is_downpayment or self.display_type
                or values.get("display_type") not in (False, "product") or not values.get("name")):
            return values
        source = self.sab_calculation_source_line_id
        cabinet = source.parent_cabinet_id
        if (cabinet and cabinet.line_type == "cabinet" and source.order_id == self.order_id
                and cabinet.order_id == self.order_id):
            label = (cabinet.description or "").strip()
            # Odoo may have prepended a product title. Its UBL writer strips that
            # title, so keep the cabinet on the same line as the description.
            name = values["name"]
            title = ""
            if self.name and name.endswith("\n" + self.name):
                title, name = name[:-len(self.name)], self.name
            if label and not name.startswith(label + " – "):
                values["name"] = "%s%s – %s" % (title, label, name)
        return values

    def _action_launch_stock_rule(self, *, previous_product_uom_qty=False):
        # The customer receives the finished cabinet. Only exclude matching,
        # generated component lines. Regular deliveries on the same SO stay native.
        parts = self.filtered(lambda line: line.sab_generated_from_calculation
            and line.sab_calculation_source_line_id
            and line.sab_calculation_source_line_id.order_id == line.order_id
            and line.sab_calculation_source_line_id.odoo_product_id == line.product_id
            and line.sab_calculation_source_line_id._sab_direct_cabinet_part())
        return super(CabinetComponentSaleLine, self - parts)._action_launch_stock_rule(
            previous_product_uom_qty=previous_product_uom_qty)


class CabinetComponentOrder(models.Model):
    _inherit = "sale.order"

    def _sab_bom_values_for_lines(self, calculation_lines):
        self.ensure_one()
        # The original generator reads calculation-item snapshots. A directly
        # quoted product has its frozen price on the offer line itself.
        direct = calculation_lines.filtered(lambda line: line.order_id == self
            and line._sab_direct_cabinet_part() and not line.component_snapshot_ids)
        commands = super()._sab_bom_values_for_lines(calculation_lines - direct)
        for line in direct:
            product = line.odoo_product_id
            unit = _matrix_add_unit(self.env, product, self.company_id)
            if not unit:
                raise ValidationError(_("Artikel oder Einheit für %s prüfen. Zulässig sind Stück, Meter und kg.")
                                      % product.display_name)
            values = dict(sequence=(len(commands) + 1) * 10, odoo_product_id=product.id, unit=unit,
                          quantity=line.quantity, unit_purchase_price=line.unit_material_purchase)
            if self.sab_bom_cabinet_first:
                values.update(sab_lv_position=(line.parent_section_id.lv_position or line.lv_position or "").strip(),
                              sab_source_calculation_line_id=line.id)
            commands.append(Command.create(values))
        return commands
