from odoo import models


class SabSupplierProductOdooUomBridge(models.Model):
    _inherit = "sab.supplier.product"

    def _sab_odoo_uom(self):
        self.ensure_one()
        xmlid = {
            "m": "uom.product_uom_meter",
            "kg": "uom.product_uom_kgm",
            "pcs": "uom.product_uom_unit",
            "set": "uom.product_uom_unit",
            "pack": "uom.product_uom_unit",
            "other": "uom.product_uom_unit",
        }.get(self.unit or "pcs", "uom.product_uom_unit")
        return self.env.ref(xmlid)

    def _sab_sync_product_uom(self):
        usage_models = tuple(self.env[name].sudo().with_context(active_test=False)
                             for name in ("stock.move", "purchase.order.line", "stock.quant",
                                          "sale.order.line", "account.move.line"))
        for supplier_product in self.filtered("active"):
            product = (
                supplier_product.odoo_product_id
                or supplier_product.product_id.odoo_product_id
            )
            if not product:
                continue
            target_uom = supplier_product._sab_odoo_uom()
            template = product.product_tmpl_id.sudo()
            if template.uom_id == target_uom:
                continue
            # The UoM belongs to the template, so consider all its variants.
            # Quants use the product's base unit, including inventory drafts
            # without a stock move. Sales and invoice lines can already bind
            # contractual quantities even if no procurement has started.
            domain = [("product_id.product_tmpl_id", "=", template.id)]
            if any(model.search_count(domain, limit=1) for model in usage_models):
                continue
            template.write({"uom_id": target_uom.id})
        return True

    def _sab_sync_supplierinfo(self):
        self._sab_sync_product_uom()
        return super()._sab_sync_supplierinfo()

    def init(self):
        super().init()
        unit_uom = self.env.ref("uom.product_uom_unit").id
        meter_uom = self.env.ref("uom.product_uom_meter").id
        kilogram_uom = self.env.ref("uom.product_uom_kgm").id
        self.env.cr.execute(
            """
            WITH source_units AS (
                SELECT product.product_tmpl_id,
                       CASE supplier_product.unit
                           WHEN 'm' THEN %s
                           WHEN 'kg' THEN %s
                           ELSE %s
                       END AS target_uom
                  FROM sab_supplier_product supplier_product
                  JOIN product_product product ON product.id = supplier_product.odoo_product_id
                 WHERE supplier_product.active
            ), selected_unit AS (
                SELECT product_tmpl_id, MIN(target_uom) AS target_uom
                  FROM source_units
                 GROUP BY product_tmpl_id
                HAVING COUNT(DISTINCT target_uom) = 1
            )
            UPDATE product_template template
               SET uom_id = selected_unit.target_uom
              FROM selected_unit
             WHERE template.id = selected_unit.product_tmpl_id
               AND template.uom_id IS DISTINCT FROM selected_unit.target_uom
               AND NOT EXISTS (
                    SELECT 1
                      FROM stock_move movement
                      JOIN product_product used_product ON used_product.id = movement.product_id
                     WHERE used_product.product_tmpl_id = template.id
               )
               AND NOT EXISTS (
                    SELECT 1
                      FROM purchase_order_line purchase_line
                      JOIN product_product used_product ON used_product.id = purchase_line.product_id
                     WHERE used_product.product_tmpl_id = template.id
               )
               AND NOT EXISTS (
                    SELECT 1
                      FROM stock_quant usage_row
                      JOIN product_product used_product ON used_product.id = usage_row.product_id
                     WHERE used_product.product_tmpl_id = template.id
               )
               AND NOT EXISTS (
                    SELECT 1
                      FROM sale_order_line usage_row
                      JOIN product_product used_product ON used_product.id = usage_row.product_id
                     WHERE used_product.product_tmpl_id = template.id
               )
               AND NOT EXISTS (
                    SELECT 1
                      FROM account_move_line usage_row
                      JOIN product_product used_product ON used_product.id = usage_row.product_id
                     WHERE used_product.product_tmpl_id = template.id
               )
            """,
            (
                meter_uom,
                kilogram_uom,
                unit_uom,
            ),
        )
