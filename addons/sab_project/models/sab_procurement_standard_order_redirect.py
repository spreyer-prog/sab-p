from odoo import fields, models, _
from odoo.exceptions import ValidationError


class SabPurchaseRequirementStandardOrderSelection(models.Model):
    _inherit = "sab.purchase.requirement"

    def action_create_standard_purchase_orders_from_selection(self):
        """Create native Odoo purchase orders only for explicitly selected rows.

        Unselected open requirements remain untouched. Supplier resolution is
        deliberately performed before the normal standard-purchase validation so
        a missing or ambiguous supplier can be resolved interactively first.
        """
        self._sab_check_standard_purchase_user()
        requirements = self.exists().filtered(
            lambda requirement: requirement.state == "open"
            and not requirement.optional
            and requirement.quantity_to_order > 0
            and (
                not requirement.odoo_purchase_line_id
                or requirement.odoo_purchase_order_id.state == "cancel"
            )
        )
        if not requirements:
            raise ValidationError(
                _(
                    "In der Auswahl befindet sich keine offene Position mit einer "
                    "Bestellmenge größer 0, für die noch keine aktive Odoo-Bestellung existiert."
                )
            )

        requirements._sab_check_native_purchase_company()

        not_released = requirements.filtered(
            lambda requirement: requirement.bom_id.purchase_release_state != "released"
        )
        if not_released:
            raise ValidationError(
                _(
                    "Die Materialanforderung muss vor der Bestellerzeugung durch "
                    "einen hinterlegten Bestellfreigeber freigegeben werden."
                )
            )

        without_product = requirements.filtered(
            lambda requirement: not requirement.odoo_product_id
        )
        if without_product:
            raise ValidationError(
                _("Für folgende Positionen fehlt ein Odoo-Produkt: %s")
                % ", ".join(without_product.mapped("name"))
            )

        legacy_ordered = requirements.filtered(
            lambda requirement: requirement.purchase_order_line_id
            and requirement.purchase_order_id.state != "cancel"
        )
        if legacy_ordered:
            raise ValidationError(
                _(
                    "Mindestens eine ausgewählte Position ist bereits in einer bisherigen "
                    "SAB-P-Bestellung enthalten. Eine doppelte Bestellung wird verhindert."
                )
            )

        SupplierProduct = self.env["sab.supplier.product"]
        today = fields.Date.today()
        needs_choice = False
        no_supplier = self.env["sab.purchase.requirement"]
        legacy_choices = []

        for requirement in requirements:
            candidates = SupplierProduct.search(
                [
                    ("active", "=", True),
                    ("odoo_product_id", "=", requirement.odoo_product_id.id),
                    ("supplier_id.partner_id", "!=", False),
                ]
            ).filtered(
                lambda candidate: (
                    not candidate.valid_from or candidate.valid_from <= today
                )
                and (
                    not candidate.valid_until or candidate.valid_until >= today
                )
            )
            if not candidates:
                no_supplier |= requirement
                continue
            if len(candidates) > 1:
                needs_choice = True
                continue
            supplier_product = candidates[0]
            if requirement.supplier_product_id != supplier_product:
                if requirement.bom_id.sab_cabinet_first and requirement.bom_id.bom_scope == 'procurement':
                    # Even a single candidate changes the reviewed material EK.
                    # Show that difference before the buyer continues.
                    needs_choice = True
                else:
                    legacy_choices.append((requirement, supplier_product))

        if no_supplier:
            return self.env['sab.supplier.assignment.wizard']._open(
                requirements=requirements, ask_confirmation=True, resume_order=True,
            )

        if needs_choice:
            context = {"active_ids": requirements.ids, "sab_requirement_ids": requirements.ids}
            # Persist the server snapshots before displaying the dialog. A
            # default-only action would capture them too late, on confirmation.
            wizard = self.env['sab.supplier.choice.wizard'].with_context(**context).create({})
            return {
                "type": "ir.actions.act_window",
                "name": _("Lieferant auswählen"),
                "res_model": "sab.supplier.choice.wizard",
                "res_id": wizard.id,
                "view_mode": "form",
                "target": "new",
                "context": context,
            }
        with self.env.cr.savepoint():
            # Validate the complete selection before any legacy auto-choice;
            # failures in later order creation must not leave partial changes.
            for requirement, supplier_product in legacy_choices:
                requirement.write({"supplier_product_id": supplier_product.id,
                                   "unit_purchase_price": supplier_product.net_purchase_price})
            return requirements.action_create_standard_purchase_orders()
