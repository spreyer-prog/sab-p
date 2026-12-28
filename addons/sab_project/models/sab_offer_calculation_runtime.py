from math import isfinite

from odoo import api, models
from odoo.exceptions import ValidationError


class SabOfferCalculationRuntime(models.Model):
    _inherit = "sab.offer.calculation.line"

    def _normalize_section_membership(self):
        for order in self.mapped("order_id"):
            cabinet = section = False
            for line in order.sab_calculation_line_ids.sorted(key=lambda x: (x.sequence, x.id)):
                dc = ds = False
                if line.line_type == "cabinet": cabinet, section = line, False
                elif line.line_type == "cabinet_end": cabinet = section = False
                elif line.line_type == "section": section, dc = line, cabinet.id if cabinet else False
                elif line.line_type == "section_end": section, dc = False, cabinet.id if cabinet else False
                elif line.line_type == "item": dc, ds = (cabinet.id if cabinet else False, section.id if section else False)
                elif line.line_type == "info": dc = cabinet.id if cabinet else False
                vals = {}
                if (line.parent_cabinet_id.id or False) != dc: vals["parent_cabinet_id"] = dc
                if (line.parent_section_id.id or False) != ds: vals["parent_section_id"] = ds
                if vals: line.with_context(skip_section_normalize=True, skip_sale_line_sync=True).write(vals)
            order.sab_calculation_line_ids._sab_sync_section_positions()
        return True

    def _prepare_source_values(self, vals):
        # During write() Odoo only passes the changed fields. Preserve the
        # existing semantic line type so assigning a cabinet product cannot
        # accidentally turn a cabinet header into a normal calculation item.
        current_line_type = (
            self.line_type
            if len(self) == 1 and self.id
            else False
        )
        target_line_type = vals.get("line_type") or current_line_type
        if not self and not vals.get("calculation_item_id"):
            vals["sab_placeholder_snapshot"] = False
        elif self and "sab_placeholder_snapshot" in vals:
            # Only a complete refresh from the catalog may replace frozen H inputs.
            if (not self.calculation_item_id or "component_snapshot_ids" not in vals
                    or vals["sab_placeholder_snapshot"] != self._snapshot_values(
                        self.calculation_item_id)["sab_placeholder_snapshot"]):
                raise ValidationError("Platzhalter bitte über den Kalkulationsartikel aktualisieren.")
        if (current_line_type == "item" and self.sab_placeholder_snapshot
                and (vals.get("odoo_product_id") or vals.get("calculation_item_id") is False
                     or target_line_type != "item")):
            vals["sab_placeholder_snapshot"] = False
            vals["component_snapshot_ids"] = [(5, 0, 0)]

        if target_line_type == "cabinet":
            vals["line_type"] = "cabinet"
            vals["calculation_item_id"] = False
            vals["parent_section_id"] = False
            vals["parent_cabinet_id"] = False
            # Cabinet products are master-data references for physical cabinet
            # and nameplate data. They intentionally do not import commercial
            # calculation values into the structural header.
            if "quantity" not in vals and not current_line_type:
                vals["quantity"] = 1.0
            return vals

        if vals.get("calculation_item_id"):
            item = self.env["sab.calculation.item"].browse(vals["calculation_item_id"]).exists()
            vals.update({"line_type": "item", "odoo_product_id": False})
            if item:
                snapshot = self._snapshot_values(item)
                if self and (self.sab_placeholder_snapshot or snapshot["sab_placeholder_snapshot"]):
                    if self.calculation_item_id != item:
                        # Replacing a mixed item must also remove all old physical parts.
                        vals.update(snapshot)
                        vals["component_snapshot_ids"] = [(5, 0, 0)] + self._component_commands(item)
                    return vals
                if (not self and "sab_placeholder_snapshot" in vals
                        and vals["sab_placeholder_snapshot"] != snapshot["sab_placeholder_snapshot"]):
                    # A copy/revision may carry an older catalog version. Only
                    # accept its frozen values if they match a readable source.
                    originals = self.search([
                        ("calculation_item_id", "=", item.id),
                        ("source_write_date", "=", vals.get("source_write_date") or False),
                        ("unit_material_purchase", "=", vals.get("unit_material_purchase", 0.0)),
                    ])
                    if not any(row.sab_placeholder_snapshot == vals["sab_placeholder_snapshot"]
                               for row in originals):
                        raise ValidationError("Die Platzhalter stimmen mit keinem gespeicherten Angebot überein.")
                for key, value in snapshot.items():
                    vals.setdefault(key, value)
                vals.setdefault("component_snapshot_ids", self._component_commands(item))
        elif vals.get("odoo_product_id"):
            product = self.env["product.product"].browse(vals["odoo_product_id"]).exists()
            vals.update({"line_type": "item", "calculation_item_id": False})
            if product:
                for key, value in self._product_values(product).items(): vals.setdefault(key, value)
        elif target_line_type in ("cabinet_end", "section", "section_end", "info"):
            vals.update({
                "line_type": target_line_type,
                "calculation_item_id": False,
                "odoo_product_id": False,
                "parent_section_id": False,
                "parent_cabinet_id": False,
                "component_snapshot_ids": [(5, 0, 0)],
            })
            if target_line_type == "section":
                vals.setdefault("quantity", 1.0)
            elif target_line_type in ("cabinet_end", "section_end", "info"):
                vals["quantity"] = 1.0
        return vals

    def _sync_customer_order_lines(self):
        SaleLine = self.env["sale.order.line"].sudo(); Product = self.env["product.product"].sudo(); Tax = self.env["account.tax"].sudo()
        for order in self.mapped("order_id"):
            if order.state not in ("draft", "sent"): continue
            SaleLine.search([("order_id", "=", order.id), ("sab_generated_from_calculation", "=", True)]).unlink()
            generic = Product.search([("default_code", "=", "SAB-CALC")], limit=1)
            if not generic:
                generic = Product.create({"name": "SAB-P Kalkulationsposition", "default_code": "SAB-CALC", "type": "service", "sale_ok": True, "purchase_ok": False})
            vat_rate = order.sab_vat_rate if order.sab_vat_rate is not False else 19.0
            tax = Tax.search([("type_tax_use", "=", "sale"), ("amount_type", "=", "percent"), ("amount", "=", vat_rate), ("company_id", "=", order.company_id.id), ("active", "=", True)], limit=1)
            # Steuern werden bewusst nicht ad hoc erzeugt: Odoo 19 verlangt u.a.
            # eine gültige Steuergruppe. Fehlt der konfigurierte Satz, bleibt die
            # Angebotszeile steuerfrei und die Konfiguration muss korrigiert werden.
            for line in order.sab_calculation_line_ids.sorted(key=lambda x: (x.sequence, x.id)):
                vals = False
                if line.line_type == "cabinet": vals = {"display_type": "line_section", "name": line.description or "Schaltschrank", "sequence": line.sequence}
                elif line.line_type == "section": vals = {"product_id": generic.id, "name": line.description or "Bauteil", "product_uom_qty": 1.0, "price_unit": line.section_total, "sequence": line.sequence}
                elif line.line_type == "item" and not line.parent_section_id:
                    product = line.odoo_product_id or generic; vals = {"product_id": product.id, "name": line.description or product.display_name, "product_uom_qty": line.quantity, "price_unit": line.unit_recommended_net_price, "sequence": line.sequence}
                elif line.line_type == "info": vals = {"display_type": "line_note", "name": line.description or "", "sequence": line.sequence}
                if vals:
                    vals.update({"order_id": order.id, "sab_generated_from_calculation": True, "sab_calculation_source_line_id": line.id})
                    # The calculation unit price precedes the quotation-level discount.
                    # Never inherit the original header discount into a technical NTG review.
                    if (not vals.get("display_type") and order.sab_project_id
                            and not order.sab_purchase_ntg_review):
                        vals["discount"] = order.sab_object_discount_percent or 0.0
                    if tax and not vals.get("display_type"): vals["tax_ids"] = [(6, 0, tax.ids)]
                    SaleLine.create(vals)
            # Freight is an order-level service, not a physical BOM component.
            freight = order.sab_transport_cost or 0.0
            if order.sab_project_id and not order.sab_purchase_ntg_review and freight:
                if (not isfinite(freight) or order.currency_id.compare_amounts(freight, 0) <= 0
                        or generic.type != 'service' or generic.invoice_policy != 'order'):
                    raise ValidationError("Frachtbetrag oder SAB-P Serviceartikel bitte prüfen.")
                SaleLine.create({
                    "order_id": order.id, "product_id": generic.id, "name": "Fracht",
                    "product_uom_qty": 1.0, "price_unit": freight, "discount": 0.0,
                    "sequence": max(order.sab_calculation_line_ids.mapped("sequence"), default=0) + 10,
                    "tax_ids": [(6, 0, tax.ids)], "sab_generated_from_calculation": True,
                    "sab_generated_freight": True, "sab_calculation_source_line_id": False,
                })
        return True

    @api.model_create_multi
    def create(self, vals_list):
        prepared=[]
        for incoming in vals_list:
            vals=dict(incoming); order_id=vals.get("order_id")
            if order_id:
                order=self.env["sale.order"].browse(order_id)
                if order.state not in ("draft","sent"): raise ValidationError("Kalkulationspositionen dürfen nach Auftragsbestätigung nicht neu angelegt werden.")
                if order.sab_offer_release_state == "released": raise ValidationError("Das Angebot ist zum Verschicken freigegeben und festgeschrieben. Bitte für Änderungen eine neue Revision anlegen.")
            prepared.append(self._prepare_source_values(vals))
        records=super().create(prepared)
        if not self.env.context.get("skip_section_normalize"): records._normalize_section_membership()
        if not self.env.context.get("skip_sale_line_sync"): records._sync_customer_order_lines()
        return records

    def write(self, vals):
        if not self.env.context.get("sab_offer_release_write"):
            for record in self:
                if record.order_id.state not in ("draft","sent"): raise ValidationError("Kalkulationspositionen eines bestätigten Auftrags sind gesperrt.")
                if record.order_id.sab_offer_release_state == "released": raise ValidationError("Das Angebot ist zum Verschicken freigegeben und festgeschrieben. Bitte für Änderungen eine neue Revision anlegen.")
        # Multi-record writes can contain different semantic line types. Prepare
        # each record separately whenever source-defining fields are touched.
        source_fields = {"line_type", "odoo_product_id", "calculation_item_id", "quantity",
                         "sab_placeholder_snapshot"}
        if len(self) > 1 and set(vals) & source_fields:
            for record in self:
                record.write(dict(vals))
            return True
        result=super().write(self._prepare_source_values(dict(vals)))
        if not self.env.context.get("skip_section_normalize") and set(vals) & {"sequence","line_type","order_id"}: self._normalize_section_membership()
        if not self.env.context.get("skip_sale_line_sync"): self._sync_customer_order_lines()
        return result

    def action_refresh_from_calculation_item(self):
        for record in self.filtered(lambda line: line.line_type == "item" and line.calculation_item_id):
            if record.order_id.state not in ("draft","sent"): raise ValidationError("Ein bestätigter Auftrag darf nicht neu berechnet werden.")
            if record.order_id.sab_offer_release_state == "released": raise ValidationError("Ein zum Verschicken freigegebenes Angebot darf nicht neu berechnet werden.")
            vals=self._snapshot_values(record.calculation_item_id); vals["component_snapshot_ids"]=[(5,0,0)]+self._component_commands(record.calculation_item_id); record.write(vals)
        return True

    def unlink(self):
        orders=self.mapped("order_id")
        for record in self:
            if record.order_id.state not in ("draft","sent"): raise ValidationError("Kalkulationspositionen eines bestätigten Auftrags sind gesperrt.")
            if record.order_id.sab_offer_release_state == "released": raise ValidationError("Ein zum Verschicken freigegebenes Angebot darf nicht neu berechnet werden.")
        result=super().unlink(); remaining=orders.mapped("sab_calculation_line_ids")
        if remaining: remaining._normalize_section_membership(); remaining._sync_customer_order_lines()
        else: self.env["sale.order.line"].sudo().search([("order_id","in",orders.ids),("sab_generated_from_calculation","=",True)]).unlink()
        return result
