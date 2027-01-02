from collections import defaultdict
from datetime import timedelta

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError
from odoo.fields import Command

from .sab_minimum_stock_native_ordering import apply_native_shared_topup
from .sab_stock_booking_boundary import completed_move_ids, newly_completed_moves


class SabSupplierOdooPurchaseBridge(models.Model):
    _inherit = "sab.supplier"

    def _sab_ensure_partner(self):
        Partner = self.env["res.partner"].sudo()
        for supplier in self:
            partner = supplier.partner_id.sudo()
            if not partner:
                partner = Partner.create(
                    {
                        "name": supplier.name,
                        "supplier_rank": 1,
                        "website": supplier.website or False,
                        "ref": supplier.supplier_number or False,
                    }
                )
                supplier.with_context(
                    skip_sab_supplier_partner_sync=True
                ).write({"partner_id": partner.id})
            else:
                values = {}
                if partner.supplier_rank < 1:
                    values["supplier_rank"] = 1
                if supplier.name and partner.name != supplier.name:
                    values["name"] = supplier.name
                if supplier.website and partner.website != supplier.website:
                    values["website"] = supplier.website
                if supplier.supplier_number and partner.ref != supplier.supplier_number:
                    values["ref"] = supplier.supplier_number
                if values:
                    partner.write(values)
        return self.mapped("partner_id")

    @api.model_create_multi
    def create(self, vals_list):
        if self.env.context.get("skip_sab_supplier_partner_sync"):
            return super().create(vals_list)
        with self.env.cr.savepoint():
            suppliers = super().create(vals_list)
            suppliers._sab_ensure_partner()
        return suppliers

    def write(self, vals):
        if (self.env.context.get("skip_sab_supplier_partner_sync")
                or not set(vals) & {"name", "supplier_number", "website", "partner_id"}):
            return super().write(vals)
        with self.env.cr.savepoint():
            result = super().write(vals)
            self._sab_ensure_partner()
        return result


class SabSupplierProductOdooPurchaseBridge(models.Model):
    _inherit = "sab.supplier.product"

    odoo_supplierinfo_id = fields.Many2one(
        "product.supplierinfo",
        string="Odoo-Lieferantenpreisliste",
        readonly=True,
        copy=False,
        ondelete="set null",
        index=True,
    )

    def _sab_supplierinfo_values(self):
        self.ensure_one()
        product = self.odoo_product_id or self.product_id.odoo_product_id
        if not product or not self.supplier_id:
            return False
        # Linking an article must not rename an existing purchase contact.
        partner = self.supplier_id.partner_id or self.supplier_id._sab_ensure_partner()
        if not partner:
            return False
        purchase_base = (
            self.purchase_price
            or self.list_price
            or self.datanorm_price
            or product.standard_price
            or 0.0
        )
        return {
            "partner_id": partner.id,
            "product_tmpl_id": product.product_tmpl_id.id,
            "product_id": product.id,
            "product_code": self.supplier_article_number or False,
            "product_name": self.datanorm_type_name or False,
            "product_uom_id": (product.uom_po_id or product.uom_id).id,
            "min_qty": max(self.minimum_order_quantity or 0.0, 0.0),
            "price": purchase_base,
            "discount": min(max(self.discount_percent or 0.0, 0.0), 100.0),
            "delay": max(self.delivery_time_days or 0, 0),
            "date_start": self.valid_from or False,
            "date_end": self.valid_until or False,
            "sequence": 1 if self.preferred else 10,
            "company_id": self.env.company.id,
            "currency_id": self.env.company.currency_id.id,
        }

    def _sab_sync_supplierinfo(self):
        SupplierInfo = self.env["product.supplierinfo"].sudo()
        for supplier_product in self.filtered("active"):
            values = supplier_product._sab_supplierinfo_values()
            if not values:
                continue
            target = supplier_product.odoo_supplierinfo_id.sudo()
            # This legacy pointer is shared across companies. Never move a
            # global or foreign native price row into the active company.
            if target and target.company_id.id != values["company_id"]:
                target = SupplierInfo.browse()
            # A same-company pointer is not proof of the correct source.
            # Never repurpose another vendor's or variant's native price row.
            if target and (target.partner_id.id != values["partner_id"]
                           or target.product_id.id != values["product_id"]):
                raise ValidationError(_(
                    "Die native Lieferantenpreiszeile gehört zu einem anderen "
                    "Lieferanten oder Artikel. Bitte die Zuordnung prüfen."
                ))
            # Keep an explicit, exact link (including legitimate native
            # price tiers). A code change must not take another row's identity.
            if not target or (target.product_code or False) != (values["product_code"] or False):
                matches = SupplierInfo.search(
                    [
                        ("partner_id", "=", values["partner_id"]),
                        ("product_id", "=", values["product_id"]),
                        ("product_code", "=", values["product_code"]),
                        ("company_id", "=", values["company_id"]),
                    ],
                    limit=2,
                )
                if len(matches) > 1 or (target and matches):
                    raise ValidationError(_(
                        "Der Lieferantenartikel hat mehrere oder widersprüchliche native "
                        "Preislistenzeilen in dieser Firma. Bitte die Zuordnung vor der Bestellung prüfen."
                    ))
                if not target:
                    target = matches
            if target:
                target.write(values)
            else:
                target = SupplierInfo.create(values)
            if supplier_product.odoo_supplierinfo_id != target:
                supplier_product.with_context(
                    skip_sab_supplierinfo_sync=True
                ).write({"odoo_supplierinfo_id": target.id})
        return True

    @api.model_create_multi
    def create(self, vals_list):
        if self.env.context.get("skip_sab_supplierinfo_sync"):
            return super().create(vals_list)
        with self.env.cr.savepoint():
            supplier_products = super().create(vals_list)
            supplier_products._sab_sync_supplierinfo()
        return supplier_products

    def write(self, vals):
        watched = {
            "active",
            "supplier_id",
            "odoo_product_id",
            "product_id",
            "supplier_article_number",
            "datanorm_type_name",
            "list_price",
            "datanorm_price",
            "purchase_price",
            "discount_percent",
            "minimum_order_quantity",
            "delivery_time_days",
            "valid_from",
            "valid_until",
            "preferred",
        }
        if self.env.context.get("skip_sab_supplierinfo_sync") or not set(vals) & watched:
            return super().write(vals)
        with self.env.cr.savepoint():
            result = super().write(vals)
            self._sab_sync_supplierinfo()
        return result


class SabPurchaseRequirementOdooPurchaseRuntime(models.Model):
    _inherit = "sab.purchase.requirement"

    odoo_purchase_line_id = fields.Many2one(
        "purchase.order.line",
        string="Odoo-Bestellposition",
        readonly=True,
        copy=False,
        ondelete="set null",
        index=True,
    )

    @api.depends(
        "quantity",
        "state",
        "stock_movement_ids.movement_type",
        "stock_movement_ids.quantity",
        "purchase_order_line_id.quantity_ordered",
        "purchase_order_line_id.quantity_received",
        "purchase_order_line_id.quantity_remaining",
        "purchase_order_line_id.order_id.state",
        "purchase_order_id.state",
        "odoo_purchase_line_id.order_id.state",
        "odoo_purchase_line_id.product_qty",
        "odoo_purchase_line_id.qty_received",
        "odoo_purchase_line_id.qty_invoiced",
    )
    @api.depends_context("uid", "company")
    def _compute_procurement_quantities(self):
        from .sab_odoo_purchase_project_status import _readable_native_purchase_order

        super()._compute_procurement_quantities()
        for requirement in self:
            line = requirement.odoo_purchase_line_id
            if not line or requirement.state == "cancel":
                continue
            order = _readable_native_purchase_order(line)
            if not order:
                # The inherited project ledger remains usable without native
                # purchase-document rights; no extra receipt allocation is assumed.
                continue

            required = max(requirement.quantity or 0.0, 0.0)
            commissioned = max(
                getattr(requirement, "commissioned_quantity", 0.0) or 0.0,
                0.0,
            )
            reserved_before_receipt = max(
                requirement.project_reserved_quantity or 0.0,
                0.0,
            )
            allocatable_received = min(
                max(line.qty_received or 0.0, 0.0),
                max(required - commissioned - reserved_before_receipt, 0.0),
            )
            allocated = min(
                reserved_before_receipt + allocatable_received,
                max(required - commissioned, 0.0),
            )
            requirement.project_reserved_quantity = allocated
            requirement.shortage_quantity = max(
                required - commissioned - allocated,
                0.0,
            )
            requirement.suggested_order_quantity = requirement.shortage_quantity

            if order.state == "cancel":
                continue
            if line.qty_received >= (line.product_qty or 0.0) - 1e-9:
                requirement.stock_status = "received"
            elif line.qty_received > 1e-9:
                requirement.stock_status = "partial_received"
            elif order.state in ("draft", "sent"):
                requirement.stock_status = "proposal"
            elif order.state == "to approve":
                requirement.stock_status = "approval"
            elif order.state == "purchase":
                requirement.stock_status = "ordered"

    def action_create_standard_purchase_orders(self):
        self._sab_check_standard_purchase_user()
        with self.env.cr.savepoint():
            requirements = self._sab_standard_purchase_requirements()
            picking_type_id = apply_native_shared_topup(requirements)
            # Shared planning may reduce a stale minimum-only proposal to zero.
            # Do not create a zero-quantity line, supplier order or allocation.
            if picking_type_id:
                requirements = requirements.filtered(lambda r: r.quantity_to_order > 0)
                if not requirements:
                    raise ValidationError(_("Der Mindestbestand ist bereits gedeckt. Keine Bestellmenge offen; bitte Vorschläge aktualisieren."))

            grouped = defaultdict(lambda: self.env["sab.purchase.requirement"])
            for requirement in requirements:
                supplier = requirement.supplier_product_id.supplier_id
                supplier._sab_ensure_partner()
                # SAB-P material EK and the synchronized supplierinfo are in
                # company currency. Never label those amounts with a foreign
                # vendor default or an inherited context default.
                partner = supplier.partner_id.with_company(self.env.company)
                preferred_currency = partner.property_purchase_currency_id
                if preferred_currency and preferred_currency != self.env.company.currency_id:
                    raise ValidationError(_(
                        "SAB-P-Materialbestellungen verwenden Firmenwährung. "
                        "Der Lieferant hat eine abweichende Bestellwährung; "
                        "bitte die Einkaufskonditionen vor der Bestellung klären."
                    ))
                requirement.supplier_product_id._sab_sync_supplierinfo()
                grouped[supplier.id] |= requirement

            created_orders = self.env["purchase.order"]
            now = fields.Datetime.now()
            for supplier_id, supplier_requirements in grouped.items():
                supplier = self.env["sab.supplier"].browse(supplier_id)
                partner = supplier.partner_id
                project_refs = supplier_requirements._sab_native_project_refs()
                project_ids = supplier_requirements.mapped("project_id").ids
                procurement_bom_ids = supplier_requirements.mapped("bom_id").ids

                line_commands = []
                for requirement in supplier_requirements.sorted(
                    key=lambda record: (
                        record.project_id.sab_project_reference or "",
                        record.source_cabinet_bom_id.name
                        if record.source_cabinet_bom_id
                        else "",
                        record.sequence,
                        record.id,
                    )
                ):
                    product = requirement.odoo_product_id
                    supplier_product = requirement.supplier_product_id
                    planned = now + timedelta(
                        days=max(supplier_product.delivery_time_days or 0, 0)
                    )
                    description = requirement._sab_native_supplier_line_description(partner)
                    # The material editor explicitly accepts and audits zero EK.
                    # A truthiness fallback would silently replace that reviewed
                    # price while creating the order and break cost transparency.
                    if requirement.bom_id.sab_cabinet_first and requirement.bom_id.bom_scope == 'procurement':
                        unit_price = requirement.unit_purchase_price
                    else:
                        unit_price = (
                            requirement.unit_purchase_price
                            or supplier_product.net_purchase_price
                            or product.standard_price
                            or 0.0
                        )
                    line_commands.append(
                        Command.create(
                            {
                                "product_id": product.id,
                                "name": description,
                                "product_qty": requirement.quantity_to_order,
                                "product_uom_id": (
                                    product.uom_po_id or product.uom_id
                                ).id,
                                "price_unit": unit_price,
                                "discount": 0.0,
                                "date_planned": planned,
                                "sab_purchase_requirement_id": requirement.id,
                            }
                        )
                    )

                order = self.env["purchase.order"].create(
                    {
                        "company_id": self.env.company.id,
                        "currency_id": self.env.company.currency_id.id,
                        **({"picking_type_id": picking_type_id, "dest_address_id": False}
                           if picking_type_id else {}),
                        "payment_term_id": partner.with_company(self.env.company).commercial_partner_id.property_supplier_payment_term_id.id,
                        "partner_id": partner.id,
                        "origin": ", ".join(project_refs),
                        "user_id": self.env.user.id,
                        "sab_is_suite_order": True,
                        "sab_supplier_id": supplier.id,
                        "sab_project_ids": [Command.set(project_ids)],
                        "sab_procurement_bom_ids": [
                            Command.set(procurement_bom_ids)
                        ],
                        "order_line": line_commands,
                    }
                )
                order._sab_consolidate_material_lines(new_draft=True)
                created_orders |= order

            return {
                "type": "ir.actions.act_window",
                "name": _("SAB-P Bestellvorschläge"),
                "res_model": "purchase.order",
                "view_mode": "list,form",
                "domain": [("id", "in", created_orders.ids)],
                "context": {"create": False},
                "target": "current",
            }


class PurchaseOrderSabPurchaseRuntime(models.Model):
    _inherit = "purchase.order"

    def _sab_sync_standard_requirement_states(self):
        for order in self:
            requirements = order.order_line._sab_material_requirements()
            if order.state == "purchase":
                requirements.filtered(lambda record: record.state == "open").write(
                    {"state": "ordered"}
                )
        return True

    def button_confirm(self):
        result = super().button_confirm()
        self._sab_sync_standard_requirement_states()
        return result

    def button_approve(self, force=False):
        result = super().button_approve(force=force)
        self._sab_sync_standard_requirement_states()
        return result


class PurchaseOrderLineSabPurchaseRuntime(models.Model):
    _inherit = "purchase.order.line"

    def unlink(self):
        grouped = self.filtered("sab_material_allocation_grouped")
        if grouped:
            domain = [('odoo_purchase_line_id', 'in', grouped.ids)]
            linked = self.env['sab.purchase.requirement'].with_context(active_test=False).search(domain)
            if len(linked) != linked.sudo().search_count(domain):
                raise ValidationError(_("Die Materialzuordnungen sind nicht vollständig einsehbar."))
            if linked:
                linked.with_context(sab_standard_purchase_link=True).write({'odoo_purchase_line_id': False})
        for line in self.filtered("sab_purchase_requirement_id"):
            requirement = line.sab_purchase_requirement_id
            if requirement.odoo_purchase_line_id == line:
                requirement.with_context(
                    sab_standard_purchase_link=True
                ).write({"odoo_purchase_line_id": False})
        return super().unlink()


class StockPickingSabPurchaseRuntime(models.Model):
    _inherit = "stock.picking"

    def button_validate(self):
        self._sab_check_positive_receipt_quantity()
        for picking in self.filtered(
            lambda record: record.sab_is_suite_receipt
            and record.picking_type_id.code == "incoming"
            and record.state not in ("done", "cancel")
        ):
            if not (picking.sab_supplier_delivery_note_number or "").strip():
                raise ValidationError(
                    "Bitte vor der Buchung des SAB-P-Wareneingangs die "
                    "Lieferanten-Lieferscheinnummer eintragen."
                )
            if not picking.sab_supplier_delivery_note_date:
                picking.sab_supplier_delivery_note_date = fields.Date.context_today(
                    picking
                )
        return super().button_validate()

    def _sab_purchase_receipts_keep_backorder(self):
        """Keep remaining quantities on native SAB-P supplier receipts only."""
        return self.filtered(
            lambda picking: picking.sab_is_suite_receipt
            and picking.picking_type_id.code == "incoming"
            and not picking.return_id
            and picking.state not in ("done", "cancel")
        )

    def _sab_check_positive_receipt_quantity(self, *, picked_only=False):
        """Never complete an incoming SAB-P receipt with no positive booked quantity."""
        for picking in self._sab_purchase_receipts_keep_backorder():
            moves = picking.move_ids.filtered(
                lambda move: move.state not in ("done", "cancel")
            )
            # Native validation marks all moves picked if no move was picked.
            # If barcode/manual picking already selected moves, only picked
            # move lines count; positive but unpicked reservations do not.
            selected = picked_only or any(move.picked for move in moves)
            if selected:
                positive = any(
                    line.picked and line.product_uom_id.compare(line.quantity, 0.0) > 0
                    for move in moves if move.picked
                    for line in move.move_line_ids
                )
            else:
                positive = any(
                    move.product_uom.compare(move.quantity, 0.0) > 0
                    for move in moves
                )
            if not positive:
                raise ValidationError(
                    "Bitte mindestens eine positive Liefermenge erfassen. "
                    "Ein Wareneingang ohne gelieferte Artikel kann nicht gebucht werden."
                )

    def _check_backorder(self):
        pending = super()._check_backorder()
        # No cancellation decision at receiving: the order remains open.
        return pending - pending._sab_purchase_receipts_keep_backorder()

    def _action_done(self):
        previously_done = completed_move_ids(self.move_ids)
        self._sab_check_positive_receipt_quantity(picked_only=True)
        keep = self._sab_purchase_receipts_keep_backorder()
        if keep and self.env.context.get("cancel_backorder"):
            # Native Odoo also passes this flag for operation types configured
            # as Never. Scope the override to SAB-P incoming receipts; do not
            # mutate shared picking-type settings or ordinary transfers.
            ordinary = self - keep
            if ordinary:
                super(StockPickingSabPurchaseRuntime, ordinary)._action_done()
            result = super(
                StockPickingSabPurchaseRuntime,
                keep.with_context(cancel_backorder=False),
            )._action_done()
        else:
            result = super()._action_done()
        requirements = newly_completed_moves(
            self.filtered("sab_is_suite_receipt").move_ids, previously_done,
        ).mapped("sab_purchase_requirement_id")
        from .sab_odoo_purchase_project_status import _native_requirement_receipt_status
        for requirement in requirements:
            line = requirement.odoo_purchase_line_id
            if not line or line.order_id.state == "cancel" or requirement.state == "cancel":
                continue
            status = _native_requirement_receipt_status(requirement, line)
            next_state = "received" if status == "received" else "ordered"
            if requirement.state != next_state:
                requirement.state = next_state
        return result


class ProjectProjectSabStandardPurchase(models.Model):
    _inherit = "project.project"

    sab_standard_purchase_order_ids = fields.Many2many(
        "purchase.order",
        string="Odoo-Bestellungen",
        compute="_compute_sab_standard_purchase_orders",
    )
    sab_standard_purchase_order_count = fields.Integer(
        string="Anzahl Odoo-Bestellungen",
        compute="_compute_sab_standard_purchase_orders",
    )

    @api.depends(
        "sab_purchase_requirement_ids.odoo_purchase_order_id",
        "sab_purchase_requirement_ids.odoo_purchase_order_id.state",
    )
    @api.depends_context("uid", "company")
    def _compute_sab_standard_purchase_orders(self):
        PurchaseOrder = self.env["purchase.order"]
        for project in self:
            # Onchange operates on pseudo-records. Only a persisted origin can
            # have existing purchase orders; never send a NewId to PostgreSQL.
            project_id = project._origin.id
            if not project_id:
                # Even an empty relational assignment checks the comodel ACL.
                project._fields["sab_standard_purchase_order_ids"]._update_cache(project, ())
                project.sab_standard_purchase_order_count = 0
                continue
            try:
                PurchaseOrder.check_access("read")
                orders = PurchaseOrder.search([
                    ("sab_is_suite_order", "=", True),
                    ("sab_project_ids", "in", [project_id]),
                    ("state", "!=", "cancel"),
                ])
                project.sab_standard_purchase_order_ids = orders
            except AccessError:
                # Odoo 19 checks the comodel ACL even for an empty M2M assignment.
                # This non-stored, user-context compute may cache only an empty tuple.
                project._fields["sab_standard_purchase_order_ids"]._update_cache(project, ())
                project.sab_standard_purchase_order_count = 0
                continue
            project.sab_standard_purchase_order_count = len(orders)

    def action_view_sab_standard_purchase_orders(self):
        self.ensure_one()
        self.check_access("read")
        self.env["purchase.order"].check_access("read")
        action = self.env["ir.actions.actions"]._for_xml_id(
            "sab_project.action_sab_standard_purchase_order_all"
        )
        action.update({
            "name": _("Odoo-Bestellungen – %s") % self.display_name,
            "domain": [
                ("sab_is_suite_order", "=", True),
                ("sab_project_ids", "in", [self.id]),
            ],
            "context": {"create": False, "search_default_sab_active": 1},
            "target": "current",
        })
        return action
