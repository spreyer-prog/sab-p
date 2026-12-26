from math import isfinite

from odoo import models
from odoo.exceptions import ValidationError


def _check_purchase_unit_selection(requirements):
    """Reject incompatible source units for the same product template before sync."""
    units_by_template = {}
    for requirement in requirements:
        expected = requirement._sab_expected_odoo_uom()
        supplier_unit = requirement.supplier_product_id._sab_odoo_uom()
        if supplier_unit != expected:
            raise ValidationError(
                "Mengeneinheiten widersprüchlich: %s: Stückliste %s, Lieferantenartikel %s."
                % (requirement.name, expected.display_name, supplier_unit.display_name)
            )
        template_id = requirement.odoo_product_id.product_tmpl_id.id
        prior = units_by_template.setdefault(template_id, expected)
        if prior != expected:
            raise ValidationError(
                "Mengeneinheiten widersprüchlich: Derselbe Artikel kann nicht gleichzeitig "
                "in unterschiedlichen Referenzeinheiten bestellt werden (%s / %s)."
                % (prior.display_name, expected.display_name)
            )


class SabPurchaseRequirementOdooUomValidation(models.Model):
    _inherit = "sab.purchase.requirement"

    def _sab_expected_odoo_uom(self):
        self.ensure_one()
        xmlid = {
            "pcs": "uom.product_uom_unit",
            "m": "uom.product_uom_meter",
            "kg": "uom.product_uom_kgm",
            "min": "uom.product_uom_minute",
            "h": "uom.product_uom_hour",
            "flat": "uom.product_uom_unit",
        }.get(self.unit or "pcs", "uom.product_uom_unit")
        return self.env.ref(xmlid)

    def _sab_check_stock_uoms(self, *units):
        """Return the ledger unit after checking every conversion's dimension.

        Odoo 19 converts factors even across unrelated reference units. Stock
        quantities in SAB-P are always expressed in the requirement's unit,
        independently of the packaging selected on a purchase order.
        """
        self.ensure_one()
        expected = self._sab_expected_odoo_uom()
        root_id = expected._sab_signal_revision_chain()[-1][0]
        for unit in (expected, *units):
            if (not unit or not isfinite(unit.factor) or unit.factor <= 0
                    or unit._sab_signal_revision_chain()[-1][0] != root_id):
                raise ValidationError(
                    "Die Lagerbuchung für %s kann nicht in %s umgerechnet "
                    "werden. Die Mengeneinheit %s gehört nicht zur passenden "
                    "Referenzeinheit oder hat einen ungültigen Faktor."
                    % (self.name, expected.display_name,
                       unit.display_name if unit else "(fehlt)")
                )
        return expected

    def _sab_standard_purchase_requirements(self):
        requirements = super()._sab_standard_purchase_requirements()
        # Product UoM lives on the template, not on a requirement or supplier.
        # Validate the whole selection before any supplier synchronization.
        _check_purchase_unit_selection(requirements)
        with self.env.cr.savepoint():
            for requirement in requirements:
                requirement.supplier_product_id._sab_sync_product_uom()
            errors = []
            for requirement in requirements:
                expected_uom = requirement._sab_expected_odoo_uom()
                product = requirement.odoo_product_id
                product.invalidate_recordset(["uom_id", "uom_po_id"])
                product_uom = product.uom_po_id or product.uom_id
                if product_uom != expected_uom:
                    errors.append(
                        "%s: Stückliste %s, Odoo-Produkt %s"
                        % (requirement.name, expected_uom.display_name, product_uom.display_name)
                    )
            if errors:
                raise ValidationError(
                    "Die Bestellung wurde nicht erzeugt, weil Mengeneinheiten "
                    "widersprüchlich sind:\n- " + "\n- ".join(errors)
                )
        return requirements
