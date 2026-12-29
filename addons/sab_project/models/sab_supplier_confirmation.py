import math

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError
from odoo.tools.float_utils import float_compare

from .sab_supplier_confirmation_scope import (
    confirmation_values, supplier_confirmation_write_scope,
)


class PurchaseOrderLineSabSupplierConfirmation(models.Model):
    _inherit = "purchase.order.line"

    sab_ordered_quantity_snapshot = fields.Float(
        string="Freigegebene Bestellmenge",
        digits="Product Unit",
        readonly=True,
        copy=False,
    )
    sab_ordered_price_snapshot = fields.Float(
        string="Freigegebener EK je Einheit",
        digits="Product Price",
        readonly=True,
        copy=False,
    )
    sab_ordered_delivery_date_snapshot = fields.Date(
        string="Ursprünglicher Liefertermin",
        readonly=True,
        copy=False,
    )
    sab_supplier_confirmed_quantity = fields.Float(
        string="AB-Menge",
        digits="Product Unit",
        copy=False,
    )
    sab_supplier_confirmed_price = fields.Float(
        string="AB-EK je Einheit",
        digits="Product Price",
        copy=False,
    )
    sab_supplier_zero_quantity_confirmed = fields.Boolean(
        string="AB-Menge ausdrücklich 0",
        help="Lieferant bestätigt keine Lieferung. Nicht mit fehlender Eingabe verwechseln.",
        copy=False,
    )
    sab_supplier_zero_price_confirmed = fields.Boolean(
        string="AB-EK ausdrücklich 0",
        help="Lieferant bestätigt eine kostenfreie Position.",
        copy=False,
    )
    sab_supplier_confirmed_delivery_date = fields.Date(
        string="AB-Liefertermin",
        copy=False,
    )
    sab_supplier_quantity_deviation = fields.Boolean(
        string="AB-Mengenabweichung",
        compute="_compute_sab_supplier_confirmation_deviation",
    )
    sab_supplier_price_deviation = fields.Boolean(
        string="AB-Preisabweichung",
        compute="_compute_sab_supplier_confirmation_deviation",
    )
    sab_supplier_delivery_deviation = fields.Boolean(
        string="AB-Terminabweichung",
        compute="_compute_sab_supplier_confirmation_deviation",
    )

    @api.onchange("sab_supplier_zero_quantity_confirmed", "sab_supplier_zero_price_confirmed")
    def _onchange_sab_confirmation_explicit_zero(self):
        for line in self:
            if line.sab_supplier_zero_quantity_confirmed:
                line.sab_supplier_confirmed_quantity = 0.0
            if line.sab_supplier_zero_price_confirmed:
                line.sab_supplier_confirmed_price = 0.0

    def _sab_validate_confirmation_values(self):
        for line in self:
            for value, explicit_zero in (
                (line.sab_supplier_confirmed_quantity, line.sab_supplier_zero_quantity_confirmed),
                (line.sab_supplier_confirmed_price, line.sab_supplier_zero_price_confirmed),
            ):
                if not math.isfinite(value) or value < 0:
                    raise ValidationError(_("AB-Menge und AB-EK müssen endlich und nicht negativ sein."))
                if explicit_zero and value != 0:
                    raise ValidationError(_("Eine ausdrücklich bestätigte Null darf keinen abweichenden Zahlenwert enthalten."))
        return True

    def _sab_confirmation_update_values(self):
        self.ensure_one()
        return confirmation_values(self, fields.Date.to_date, fields.Datetime.to_datetime)

    def _sab_confirmation_differs_from_current(self):
        return bool(self._sab_confirmation_update_values())

    @api.depends(
        "sab_ordered_quantity_snapshot",
        "sab_ordered_price_snapshot",
        "sab_ordered_delivery_date_snapshot",
        "sab_supplier_confirmed_quantity",
        "sab_supplier_confirmed_price",
        "sab_supplier_zero_quantity_confirmed",
        "sab_supplier_zero_price_confirmed",
        "product_qty",
        "price_unit",
        "date_planned",
        "sab_supplier_confirmed_delivery_date",
        "product_uom_id",
        "order_id.currency_id",
    )
    def _compute_sab_supplier_confirmation_deviation(self):
        for line in self:
            quantity_reference = (
                line.sab_ordered_quantity_snapshot
                if line.sab_ordered_quantity_snapshot
                else line.product_qty
            )
            price_reference = (
                line.sab_ordered_price_snapshot
                if line.sab_ordered_quantity_snapshot or line.sab_ordered_price_snapshot
                else line.price_unit
            )
            date_reference = (
                line.sab_ordered_delivery_date_snapshot
                or (fields.Date.to_date(line.date_planned) if line.date_planned else False)
            )
            current_changes = line._sab_confirmation_update_values()
            line.sab_supplier_quantity_deviation = bool(
                'product_qty' in current_changes or
                (line.sab_supplier_confirmed_quantity or line.sab_supplier_zero_quantity_confirmed)
                and float_compare(
                    line.sab_supplier_confirmed_quantity,
                    quantity_reference or 0.0,
                    precision_rounding=line.product_uom_id.rounding,
                )
            )
            currency = line.order_id.currency_id or line.company_id.currency_id
            line.sab_supplier_price_deviation = bool(
                'price_unit' in current_changes or
                (line.sab_supplier_confirmed_price or line.sab_supplier_zero_price_confirmed)
                and float_compare(
                    line.sab_supplier_confirmed_price,
                    price_reference or 0.0,
                    precision_rounding=currency.rounding,
                )
            )
            line.sab_supplier_delivery_deviation = bool(
                'date_planned' in current_changes or
                line.sab_supplier_confirmed_delivery_date
                and date_reference
                and line.sab_supplier_confirmed_delivery_date != date_reference
            )


class PurchaseOrderSabSupplierConfirmation(models.Model):
    _inherit = "purchase.order"

    sab_supplier_confirmation_number = fields.Char(
        string="Lieferanten-Auftragsbestätigung",
        copy=False,
        index=True,
    )
    sab_supplier_confirmation_date = fields.Date(
        string="Auftragsbestätigung vom",
        copy=False,
    )
    sab_supplier_confirmation_file = fields.Binary(
        string="Auftragsbestätigung",
        attachment=True,
        copy=False,
    )
    sab_supplier_confirmation_filename = fields.Char(
        string="Dateiname Auftragsbestätigung",
        copy=False,
    )
    sab_supplier_confirmation_state = fields.Selection(
        [
            ("none", "Nicht erfasst"),
            ("matched", "AB stimmt überein"),
            ("deviation", "AB mit Abweichung"),
            ("accepted", "AB-Abweichung freigegeben"),
        ],
        string="AB-Status",
        default="none",
        required=True,
        readonly=True,
        copy=False,
        tracking=True,
        index=True,
    )
    sab_supplier_confirmation_accepted_by_id = fields.Many2one(
        "res.users",
        string="AB freigegeben durch",
        readonly=True,
        copy=False,
    )
    sab_supplier_confirmation_accepted_at = fields.Datetime(
        string="AB freigegeben am",
        readonly=True,
        copy=False,
    )
    sab_supplier_confirmation_can_edit = fields.Boolean(
        compute="_compute_sab_supplier_confirmation_can_edit",
    )

    @api.depends_context("uid")
    def _compute_sab_supplier_confirmation_can_edit(self):
        allowed = (self.env.is_superuser()
                   or self.env.user.has_group("sab_project.group_sab_purchasing"))
        for order in self:
            order.sab_supplier_confirmation_can_edit = allowed

    sab_supplier_confirmation_has_deviation = fields.Boolean(
        string="AB-Abweichung vorhanden",
        compute="_compute_sab_supplier_confirmation_summary",
    )

    @api.depends(
        "order_line.sab_purchase_requirement_id",
        "order_line.sab_free_stock_article_id",
        "order_line.product_id",
        "order_line.display_type",
        "order_line.sab_supplier_quantity_deviation",
        "order_line.sab_supplier_price_deviation",
        "order_line.sab_supplier_delivery_deviation",
        "order_line.product_qty",
        "order_line.price_unit",
        "order_line.date_planned",
        "order_line.sab_supplier_confirmed_quantity",
        "order_line.sab_supplier_confirmed_price",
        "order_line.sab_supplier_confirmed_delivery_date",
        "order_line.sab_supplier_zero_quantity_confirmed",
        "order_line.sab_supplier_zero_price_confirmed",
    )
    def _compute_sab_supplier_confirmation_summary(self):
        for order in self:
            lines = order._sab_confirmation_lines()
            order.sab_supplier_confirmation_has_deviation = any(
                line.sab_supplier_quantity_deviation
                or line.sab_supplier_price_deviation
                or line.sab_supplier_delivery_deviation
                or line._sab_confirmation_differs_from_current()
                for line in lines
            )

    def _sab_confirmation_lines(self):
        self.ensure_one()
        return self.order_line.filtered(
            lambda line: not line.display_type and line.product_id
            and (line.sab_purchase_requirement_id or line.sab_free_stock_article_id)
        )

    def _sab_check_confirmation_editor(self):
        if (
            self.env.is_superuser()
            or self.env.user.has_group("sab_project.group_sab_purchasing")
        ):
            return True
        raise AccessError(
            "Lieferanten-Auftragsbestätigungen dürfen nur durch den SAB-P Einkauf erfasst werden."
        )

    def _sab_snapshot_approved_order_values(self):
        for order in self.filtered(lambda order: order.sab_is_suite_order and order.state == "purchase"):
            order.check_access("read")
            if order.company_id not in order.env.companies:
                raise AccessError("Keine Berechtigung für diese Firma.")
            lines = order._sab_confirmation_lines()
            lines.check_access("read")
            for line in lines:
                values = {}
                if not line.sab_ordered_quantity_snapshot:
                    values["sab_ordered_quantity_snapshot"] = line.product_qty
                if not line.sab_ordered_quantity_snapshot and not line.sab_ordered_price_snapshot:
                    values["sab_ordered_price_snapshot"] = line.price_unit
                if not line.sab_ordered_delivery_date_snapshot:
                    values["sab_ordered_delivery_date_snapshot"] = (
                        fields.Date.to_date(line.date_planned)
                        if line.date_planned
                        else False
                    )
                if values:
                    # A pure approver may approve, not edit commercial lines.
                    # Only these server-derived reference fields are written.
                    target = line.sudo() if order._sab_is_pure_purchase_approver() else line
                    target.write(values)
        return True

    def button_approve(self, force=False):
        result = super().button_approve(force=force)
        self.filtered(lambda order: order.state == "purchase")._sab_snapshot_approved_order_values()
        return result

    def action_sab_record_supplier_confirmation(self):
        self._sab_check_confirmation_editor()
        for order in self:
            if not order.sab_is_suite_order or order.state != "purchase":
                raise ValidationError(
                    "Eine Lieferanten-Auftragsbestätigung kann erst zu einer freigegebenen SAB-P-Bestellung erfasst werden."
                )
            if not (order.sab_supplier_confirmation_number or "").strip():
                raise ValidationError("Bitte die Nummer der Lieferanten-Auftragsbestätigung eintragen.")
            if not order.sab_supplier_confirmation_date:
                raise ValidationError("Bitte das Datum der Lieferanten-Auftragsbestätigung eintragen.")

            lines = order._sab_confirmation_lines()
            lines._sab_validate_confirmation_values()
            order._sab_snapshot_approved_order_values()
            for line in lines:
                values = {}
                if not line.sab_supplier_confirmed_quantity and not line.sab_supplier_zero_quantity_confirmed:
                    values["sab_supplier_confirmed_quantity"] = line.product_qty
                if not line.sab_supplier_confirmed_price and not line.sab_supplier_zero_price_confirmed:
                    values["sab_supplier_confirmed_price"] = line.price_unit
                if not line.sab_supplier_confirmed_delivery_date:
                    values["sab_supplier_confirmed_delivery_date"] = (
                        fields.Date.to_date(line.date_planned)
                        if line.date_planned
                        else fields.Date.context_today(order)
                    )
                if values:
                    line.write(values)

            order.invalidate_recordset()
            if order.sab_supplier_confirmation_has_deviation:
                order.write(
                    {
                        "sab_supplier_confirmation_state": "deviation",
                        "sab_supplier_confirmation_accepted_by_id": False,
                        "sab_supplier_confirmation_accepted_at": False,
                    }
                )
                order.message_post(
                    body=_(
                        "Lieferanten-Auftragsbestätigung %s erfasst. Es bestehen Abweichungen zur freigegebenen Bestellung."
                    )
                    % order.sab_supplier_confirmation_number
                )
            else:
                # A matching AB confirms the existing delivery day, not a
                # new midnight timestamp or a previous acceptance decision.
                order.write({
                    "sab_supplier_confirmation_state": "matched",
                    "sab_supplier_confirmation_accepted_by_id": False,
                    "sab_supplier_confirmation_accepted_at": False,
                })
                order.message_post(
                    body=_("Lieferanten-Auftragsbestätigung %s ohne Abweichung erfasst.")
                    % order.sab_supplier_confirmation_number
                )
        return True

    def _sab_check_confirmation_acceptance(self):
        for order in self:
            if order.company_id not in self.env.companies:
                raise AccessError(_("Keine Berechtigung für diese Firma."))
            if (not order.sab_is_suite_order or order.state != "purchase"
                    or order.sab_supplier_confirmation_state != "deviation"):
                raise ValidationError("Für diese Bestellung liegt keine freizugebende AB-Abweichung vor.")
            lines = order._sab_confirmation_lines()
            lines._sab_lock_membership_change()
            lines.invalidate_recordset()
            lines.check_access("write")
            lines._sab_validate_confirmation_values()
            for line in lines:
                if line.sab_supplier_zero_quantity_confirmed:
                    raise ValidationError(_(
                        "Der Lieferant bestätigt eine Nullmenge. Bitte den offenen Bestellbedarf "
                        "gesondert klären; die Bestellung wird nicht automatisch storniert."
                    ))
                price_changed = "price_unit" in line._sab_confirmation_update_values()
                if price_changed and (
                    line.qty_received or line.qty_invoiced or line.invoice_lines
                    or line.move_ids.filtered(lambda move: move.state == "done")
                ):
                    raise ValidationError(_(
                        "Ein bestätigter Nullpreis oder eine andere Preisänderung darf nach "
                        "Wareneingang oder Rechnung nicht automatisch übernommen werden. "
                        "Bitte die Belege gesondert klären."
                    ))
                confirmed_qty = line.sab_supplier_confirmed_quantity or line.product_qty
                if ((line.sab_free_stock_article_id or line.sab_material_allocation_grouped)
                        and confirmed_qty != line.product_qty):
                    raise ValidationError(_(
                        "Mengenabweichungen bei Lager- oder Sammelpositionen müssen vor der Übernahme "
                        "mit der Materialzuordnung und Artikel-Ampel neu geprüft werden."
                    ))
        return True

    def action_sab_accept_supplier_confirmation(self):
        if not (
            self.env.is_superuser()
            or self.env.user.has_group("sab_project.group_sab_purchase_approver")
        ):
            raise AccessError(
                "Abweichende Lieferanten-Auftragsbestätigungen dürfen nur durch die SAB-P Bestellfreigabe übernommen werden."
            )
        self.check_access("write")
        with self.env.cr.savepoint():
            self._sab_lock_membership_heads()
            self.invalidate_recordset()
            self._sab_check_confirmation_acceptance()
            return self._sab_apply_supplier_confirmation()

    def _sab_apply_supplier_confirmation(self):
        for order in self:
            quantity_changed = False
            for line in order._sab_confirmation_lines():
                confirmed_qty = line.sab_supplier_confirmed_quantity or line.product_qty
                if float_compare(
                    confirmed_qty,
                    line.qty_received or 0.0,
                    precision_rounding=line.product_uom_id.rounding,
                ) < 0:
                    raise ValidationError(
                        _("Die bestätigte Menge für %s liegt unter der bereits gelieferten Menge.")
                        % line.product_id.display_name
                    )
                values = line._sab_confirmation_update_values()
                if values:
                    with supplier_confirmation_write_scope(line, values):
                        line.write(values)
                    quantity_changed |= "product_qty" in values
            # A supplier cannot expand a previously approved quantity scope.
            # The surrounding savepoint rolls back all native moves on failure.
            if quantity_changed:
                order._sab_assert_signal_group_approvals()
            accepted = {
                "sab_supplier_confirmation_state": "accepted",
                "sab_supplier_confirmation_accepted_by_id": self.env.user.id,
                "sab_supplier_confirmation_accepted_at": fields.Datetime.now(),
            }
            with supplier_confirmation_write_scope(order, accepted):
                order.write(accepted)
            order.message_post(
                body=_("Abweichende Auftragsbestätigung %s freigegeben und in die Bestellung übernommen durch %s.")
                % (
                    order.sab_supplier_confirmation_number,
                    self.env.user.display_name,
                )
            )
        return True
