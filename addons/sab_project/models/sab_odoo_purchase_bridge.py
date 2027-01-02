from collections import defaultdict
from datetime import timedelta

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError
from odoo.fields import Command


def _validated_supplier_article_number(article, requirement_name):
    """The selected supplier number is a single commercial reference, not text."""
    number = article.supplier_article_number or ""
    if not number.strip() or number.splitlines() != [number]:
        raise ValidationError(_(
            "Die Lieferantenartikelnummer fehlt oder ist nicht einzeilig: %s"
        ) % requirement_name)
    return number.strip()


def _document_supplier_reference(line):
    """Read the actual native document, not a mutable supplier master field."""
    if (line.display_type or not line.order_id.sab_is_suite_order
            or bool(line.sab_purchase_requirement_id) == bool(line.sab_free_stock_article_id)):
        return False
    prefix = "Lieferanten-Art.-Nr.:"
    codes = [part.strip()[len(prefix):].strip() for part in (line.name or "").splitlines()
             if part.strip().startswith(prefix)]
    return codes[0] if len(codes) == 1 and codes[0] else False


class SabPurchaseRequirementOdooBridge(models.Model):
    _inherit = "sab.purchase.requirement"

    odoo_purchase_line_id = fields.Many2one(
        "purchase.order.line",
        string="Odoo-Bestellposition",
        readonly=True,
        copy=False,
        ondelete="restrict",
        index=True,
    )
    sab_purchase_signal = fields.Selection(
        related="odoo_product_id.product_tmpl_id.sab_purchase_signal",
        string="Artikel-Ampel",
        readonly=True,
    )
    sab_purchase_max_quantity = fields.Float(
        related="odoo_product_id.product_tmpl_id.sab_purchase_max_quantity",
        string="Gelbe Höchstmenge",
        readonly=True,
    )

    odoo_purchase_order_id = fields.Many2one(
        related="odoo_purchase_line_id.order_id",
        string="Odoo-Bestellung",
        store=True,
        readonly=True,
    )
    odoo_purchase_state = fields.Selection(
        related="odoo_purchase_order_id.state",
        string="Odoo-Bestellstatus",
        store=True,
        readonly=True,
    )
    odoo_receipt_status = fields.Selection(
        related="odoo_purchase_order_id.receipt_status",
        string="Odoo-Wareneingangsstatus",
        store=True,
        readonly=True,
    )
    odoo_invoice_status = fields.Selection(
        related="odoo_purchase_order_id.invoice_status",
        string="Odoo-Rechnungsstatus",
        store=True,
        readonly=True,
    )
    odoo_quantity_received = fields.Float(
        compute="_compute_sab_ordered_shares",
        string="Über Odoo geliefert",
        digits="Product Unit",
        store=True,
        readonly=True,
    )
    odoo_quantity_invoiced = fields.Float(
        compute="_compute_sab_ordered_shares",
        string="Über Odoo berechnet",
        digits="Product Unit",
        store=True,
        readonly=True,
    )
    @api.depends(
        'odoo_purchase_line_id', 'odoo_purchase_line_id.sab_material_allocation_grouped',
        'odoo_purchase_line_id.qty_received', 'odoo_purchase_line_id.qty_invoiced',
        'odoo_purchase_line_id.move_ids.state', 'odoo_purchase_line_id.move_ids.quantity',
        'odoo_purchase_line_id.move_ids.to_refund', 'odoo_purchase_line_id.move_ids.product_uom',
        'odoo_purchase_line_id.move_ids.sab_purchase_requirement_id',
        'odoo_purchase_line_id.move_ids.origin_returned_move_id',
    )
    def _compute_sab_ordered_shares(self):
        """Show net receipts by source, never repeat a grouped PO total on every UV.

        Vendor bills refer to the commercial line. Attribute their quantity for
        internal display to receipts first, then to the open quantities in the
        same stable order as receipt preparation. Do not alter invoice lines.
        """
        from .sab_odoo_purchase_project_status import _native_line_quantities_in_uom
        shares = {}
        for requirement in self:
            line = requirement.odoo_purchase_line_id
            if not line or not line.sab_material_allocation_grouped:
                requirement.odoo_quantity_received = line.qty_received if line else 0.0
                requirement.odoo_quantity_invoiced = line.qty_invoiced if line else 0.0
                continue
            if line.id not in shares:
                rows = line._sab_allocation_rows().sorted(
                    key=lambda row: (not bool(row.requirement_id), row.id))
                incoming = {}
                invoiced = {}
                try:
                    line._sab_check_persisted_material_allocations()
                    for row in rows:
                        _ordered, qty = _native_line_quantities_in_uom(
                            line, line.product_uom_id, requirement._sab_check_stock_uoms,
                            round_quantity=False, allocation=row)
                        incoming[row.requirement_id.id] = qty
                    remaining = abs(line.qty_invoiced)
                    sign = -1 if line.qty_invoiced < 0 else 1
                    for delivered in (True, False):
                        for row in rows:
                            identity = row.requirement_id.id
                            received = max(0.0, incoming[identity])
                            capacity = received if delivered else max(0.0, row.quantity - received)
                            part = min(remaining, capacity)
                            invoiced[identity] = invoiced.get(identity, 0.0) + sign * part
                            remaining -= part
                except ValidationError:
                    # The separate sab_native_quantity_issue field reports
                    # invalid evidence. Never multiply a suspect total.
                    incoming, invoiced = {}, {}
                shares[line.id] = incoming, invoiced
            incoming, invoiced = shares[line.id]
            requirement.odoo_quantity_received = incoming.get(requirement.id, 0.0)
            requirement.odoo_quantity_invoiced = invoiced.get(requirement.id, 0.0)

    expected_delivery_date = fields.Date(
        string="Voraussichtlicher Liefertermin",
        compute="_compute_expected_delivery_date_bridge",
        store=True,
        readonly=True,
    )

    @api.depends(
        "purchase_order_line_id.expected_delivery_date",
        "odoo_purchase_line_id.date_planned",
        "odoo_purchase_line_id.order_id.state",
    )
    def _compute_expected_delivery_date_bridge(self):
        for requirement in self:
            standard_line = requirement.odoo_purchase_line_id
            if standard_line and standard_line.order_id.state != "cancel":
                requirement.expected_delivery_date = fields.Date.to_date(
                    standard_line.date_planned
                )
            else:
                requirement.expected_delivery_date = (
                    requirement.purchase_order_line_id.expected_delivery_date
                    if requirement.purchase_order_line_id
                    else False
                )

    @api.depends(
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
            if not order or order.state == "cancel":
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

    def _sab_check_standard_purchase_user(self):
        if (
            self.env.is_superuser()
            or self.env.user.has_group("sab_project.group_sab_purchasing")
        ):
            return True
        raise AccessError(
            "Echte Odoo-Bestellungen dürfen nur durch einen im "
            "Mitarbeiterprofil freigeschalteten Einkaufsmitarbeiter erzeugt werden."
        )

    def _sab_check_native_purchase_company(self):
        """Use the active purchasing company, never a foreign RFQ default."""
        company = self.env.company
        default_company = self.env.context.get("default_company_id")
        if default_company and default_company != company.id:
            raise ValidationError(
                _("Die Bestellvorgabe gehört zu einem anderen Unternehmen. "
                  "Bitte den Einkauf im aktuell ausgewählten Unternehmen öffnen.")
            )
        self._sab_check_bom_source()
        for bom in self.mapped("bom_id"):
            order = bom._sab_purchase_workflow_order()
            if not order or order.company_id.id != company.id:
                raise ValidationError(
                    _("Alle ausgewählten Materialpositionen müssen zum aktuell "
                      "ausgewählten Unternehmen gehören. Bitte die Bedarfe "
                      "unternehmensweise bestellen.")
                )
        return True

    def _sab_check_native_supplier_articles(self, company=None):
        """Recheck the chosen supplier article immediately before ordering."""
        company = company if company is not None else self.env.company
        today = fields.Date.today()
        for requirement in self:
            article = requirement.supplier_product_id
            product = article.odoo_product_id or article.product_id.odoo_product_id
            if not article.active or product != requirement.odoo_product_id:
                raise ValidationError(_(
                    "Der gewählte Lieferantenartikel ist inaktiv oder gehört nicht zum "
                    "bestellten Produkt. Bitte Lieferant neu zuordnen: %s"
                ) % requirement.name)
            supplier = article.supplier_id
            partner = supplier.partner_id if supplier else False
            if not supplier or not supplier.active or not partner or not partner.active:
                raise ValidationError(_(
                    "Der Lieferant oder Lieferantenkontakt ist inaktiv oder fehlt. "
                    "Bitte Lieferant neu zuordnen: %s"
                ) % requirement.name)
            if not product or not product.active:
                raise ValidationError(_(
                    "Der bestellte Artikel ist inaktiv oder fehlt. Bitte Artikel prüfen: %s"
                ) % requirement.name)
            if ((product.company_id and product.company_id != company)
                    or (partner.company_id and partner.company_id != company)):
                raise ValidationError(_(
                    "Artikel oder Lieferantenkontakt gehören zu einem anderen Unternehmen. "
                    "Bitte Materialzuordnung prüfen: %s"
                ) % requirement.name)
            if ((article.valid_from and article.valid_from > today)
                    or (article.valid_until and article.valid_until < today)):
                raise ValidationError(_(
                    "Der gewählte Lieferantenartikel ist nicht aktuell gültig. "
                    "Bitte Lieferant neu zuordnen: %s"
                ) % requirement.name)
            _validated_supplier_article_number(article, requirement.name)
        return True

    def _sab_native_supplier_line_description(self, partner):
        self.ensure_one()
        # Do not let an inherited partner/seller context pick another supplier's
        # name or code. The chosen SAB-P article is the only supplier reference.
        description = self.odoo_product_id.with_context(
            lang=partner.lang or self.env.user.lang,
            partner_id=False, seller_id=False, display_default_code=True,
        ).display_name
        number = _validated_supplier_article_number(self.supplier_product_id, self.name)
        if any(part.strip().startswith("Lieferanten-Art.-Nr.:") for part in description.splitlines()):
            raise ValidationError(_("Der Artikeltext enthält bereits eine Lieferantenartikelnummer: %s") % self.name)
        return description + "\nLieferanten-Art.-Nr.: " + number

    def _sab_standard_purchase_requirements(self):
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
                "In der Auswahl befindet sich keine offene Position mit einer "
                "Bestellmenge größer 0, für die noch keine aktive Odoo-Bestellung existiert."
            )

        requirements._sab_check_native_purchase_company()

        not_released = requirements.filtered(
            lambda requirement: requirement.bom_id.purchase_release_state
            != "released"
        )
        if not_released:
            raise ValidationError(
                "Die Materialanforderung muss vor der Bestellerzeugung durch "
                "einen hinterlegten Bestellfreigeber freigegeben werden."
            )

        legacy_ordered = requirements.filtered(
            lambda requirement: requirement.purchase_order_line_id
            and requirement.purchase_order_id.state != "cancel"
        )
        if legacy_ordered:
            raise ValidationError(
                "Mindestens eine ausgewählte Position ist bereits in einer bisherigen "
                "SAB-P-Bestellung enthalten. Eine doppelte Bestellung wird verhindert."
            )

        without_product = requirements.filtered(
            lambda requirement: not requirement.odoo_product_id
        )
        if without_product:
            raise ValidationError(
                "Für folgende Positionen fehlt ein Odoo-Produkt: %s"
                % ", ".join(without_product.mapped("name"))
            )

        without_supplier = requirements.filtered(
            lambda requirement: not requirement.supplier_product_id.supplier_id
            or not requirement.supplier_product_id.supplier_id.partner_id
        )
        if without_supplier:
            raise ValidationError(
                "Für folgende Positionen fehlt ein Lieferant mit verknüpftem "
                "Odoo-Kontakt: %s"
                % ", ".join(without_supplier.mapped("name"))
            )
        requirements._sab_check_native_supplier_articles()
        return requirements

    def _sab_native_project_refs(self):
        """Keep the origin of each project, including legacy projects without numbers."""
        references = set()
        for project in self.mapped("project_id"):
            reference = (project.sab_project_reference or "").strip()
            if not reference:
                reference = (project.display_name or "").strip()
            if reference:
                references.add(reference)
        return sorted(references)

    def action_create_standard_purchase_orders(self):
        self._sab_check_standard_purchase_user()
        requirements = self._sab_standard_purchase_requirements()

        grouped = defaultdict(lambda: self.env["sab.purchase.requirement"])
        for requirement in requirements:
            grouped[requirement.supplier_product_id.supplier_id.id] |= requirement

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
                line_commands.append(
                    Command.create(
                        {
                            "product_id": product.id,
                            "name": description,
                            "product_qty": requirement.quantity_to_order,
                            "product_uom_id": (
                                product.uom_po_id or product.uom_id
                            ).id,
                            "price_unit": requirement.unit_purchase_price,
                            "date_planned": planned,
                            "sab_purchase_requirement_id": requirement.id,
                        }
                    )
                )

            order = self.env["purchase.order"].create(
                {
                    "company_id": self.env.company.id,
                    "payment_term_id": partner.with_company(self.env.company).commercial_partner_id.property_supplier_payment_term_id.id,
                    "partner_id": partner.id,
                    "origin": ", ".join(project_refs),
                    "sab_is_suite_order": True,
                    "sab_supplier_id": supplier.id,
                    "sab_project_ids": [Command.set(project_ids)],
                    "sab_procurement_bom_ids": [
                        Command.set(procurement_bom_ids)
                    ],
                    "order_line": line_commands,
                }
            )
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


class PurchaseOrderSabBridge(models.Model):
    _inherit = "purchase.order"

    sab_is_suite_order = fields.Boolean(
        string="SAB-P Bestellung",
        default=False,
        copy=False,
        index=True,
    )
    sab_supplier_id = fields.Many2one(
        "sab.supplier",
        string="SAB-P Lieferant",
        copy=False,
        ondelete="restrict",
        index=True,
    )
    sab_project_ids = fields.Many2many(
        "project.project",
        relation="sab_odoo_purchase_order_project_rel",
        column1="purchase_order_id",
        column2="project_id",
        string="SAB-P Projekte",
        copy=False,
    )
    sab_procurement_bom_ids = fields.Many2many(
        "sab.project.bom",
        relation="sab_odoo_purchase_order_bom_rel",
        column1="purchase_order_id",
        column2="bom_id",
        string="Materialanforderungen",
        copy=False,
    )
    sab_source_cabinet_bom_ids = fields.Many2many(
        "sab.project.bom",
        string="Verteiler / Schaltschränke",
        compute="_compute_sab_purchase_context",
    )
    sab_requirement_count = fields.Integer(
        string="Materialpositionen",
        compute="_compute_sab_purchase_context",
    )

    @api.depends(
        "order_line.sab_purchase_requirement_id",
        "order_line.sab_material_allocation_grouped",
        "order_line.sab_source_cabinet_bom_id",
    )
    def _compute_sab_purchase_context(self):
        for order in self:
            requirements = order.order_line._sab_material_requirements()
            order.sab_requirement_count = len(requirements)
            order.sab_source_cabinet_bom_ids = requirements.mapped("source_cabinet_bom_id")

    def action_sab_view_material_requirements(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Materialpositionen – %s") % self.name,
            "res_model": "sab.purchase.requirement",
            "view_mode": "list,form",
            "domain": [
                ("odoo_purchase_order_id", "=", self.id),
            ],
            "target": "current",
        }

    def button_cancel(self):
        lines = self.order_line.filtered("sab_purchase_requirement_id")
        result = super().button_cancel()
        for line in lines:
            linked = line._sab_material_requirements().filtered(
                lambda requirement: requirement.odoo_purchase_line_id == line)
            if linked and line.qty_received <= 1e-9 and not line.invoice_lines:
                linked.with_context(
                    sab_standard_purchase_link=True
                ).write({"odoo_purchase_line_id": False})
        return result


class PurchaseOrderLineSabBridge(models.Model):
    _inherit = "purchase.order.line"

    sab_purchase_requirement_id = fields.Many2one(
        "sab.purchase.requirement",
        string="SAB-P Materialposition",
        copy=False,
        ondelete="restrict",
        index=True,
    )
    sab_purchase_signal = fields.Selection(
        related="product_id.product_tmpl_id.sab_purchase_signal",
        string="Artikel-Ampel",
        readonly=True,
    )
    sab_purchase_max_quantity = fields.Float(
        related="product_id.product_tmpl_id.sab_purchase_max_quantity",
        string="Gelbe Höchstmenge",
        readonly=True,
    )

    sab_project_id = fields.Many2one(
        related="sab_purchase_requirement_id.project_id",
        string="SAB-P Projekt",
        store=True,
        readonly=True,
    )
    sab_procurement_bom_id = fields.Many2one(
        related="sab_purchase_requirement_id.bom_id",
        string="Materialanforderung",
        store=True,
        readonly=True,
    )
    sab_source_cabinet_bom_id = fields.Many2one(
        related="sab_purchase_requirement_id.source_cabinet_bom_id",
        string="Verteiler / Schaltschrank",
        store=True,
        readonly=True,
    )
    sab_supplier_product_id = fields.Many2one(
        related="sab_purchase_requirement_id.supplier_product_id",
        string="SAB-P Lieferantenartikel",
        store=True,
        readonly=True,
    )
    sab_supplier_article_number = fields.Char(
        related="sab_supplier_product_id.supplier_article_number",
        string="Lieferanten-Art.-Nr.",
        store=True,
        readonly=True,
    )

    sab_ordered_supplier_article_number = fields.Char(
        string="Lieferanten-Art.-Nr. (Bestelltext)",
        compute="_compute_sab_ordered_supplier_article_number",
        readonly=True,
        help="Tatsächlich im Bestelltext enthaltene eindeutige Lieferantenartikelnummer. "
             "Bei fehlender oder mehrdeutiger Zuordnung bleibt das Feld leer.",
    )

    @api.depends("name", "display_type", "order_id.sab_is_suite_order",
                 "sab_purchase_requirement_id", "sab_free_stock_article_id")
    def _compute_sab_ordered_supplier_article_number(self):
        for line in self:
            line.sab_ordered_supplier_article_number = _document_supplier_reference(line)

    @api.model_create_multi
    def create(self, vals_list):
        requirement_ids = [
            values.get("sab_purchase_requirement_id")
            for values in vals_list
            if values.get("sab_purchase_requirement_id")
        ]
        existing = self.env["sab.purchase.requirement"].browse(
            requirement_ids
        ).filtered(
            lambda requirement: requirement.odoo_purchase_line_id
            and requirement.odoo_purchase_order_id.state != "cancel"
        )
        if existing:
            raise ValidationError(
                "Mindestens eine Materialposition ist bereits mit einer aktiven "
                "Odoo-Bestellposition verknüpft."
            )

        lines = super().create(vals_list)
        for line in lines.filtered("sab_purchase_requirement_id"):
            line.sab_purchase_requirement_id.with_context(
                sab_standard_purchase_link=True
            ).write({"odoo_purchase_line_id": line.id})
        return lines

    def unlink(self):
        links = [
            (line.sab_purchase_requirement_id, line)
            for line in self
            if line.sab_purchase_requirement_id
        ]
        result = super().unlink()
        for requirement, line in links:
            if requirement.exists() and requirement.odoo_purchase_line_id.id == line.id:
                requirement.with_context(
                    sab_standard_purchase_link=True
                ).write({"odoo_purchase_line_id": False})
        return result


class StockMoveSabPurchaseBridge(models.Model):
    _inherit = "stock.move"

    sab_purchase_requirement_id = fields.Many2one(
        related="purchase_line_id.sab_purchase_requirement_id",
        string="SAB-P Materialposition",
        store=True,
        readonly=True,
    )
    sab_project_id = fields.Many2one(
        related="purchase_line_id.sab_project_id",
        string="SAB-P Projekt",
        store=True,
        readonly=True,
    )
    sab_procurement_bom_id = fields.Many2one(
        related="purchase_line_id.sab_procurement_bom_id",
        string="Materialanforderung",
        store=True,
        readonly=True,
    )
    sab_source_cabinet_bom_id = fields.Many2one(
        related="purchase_line_id.sab_source_cabinet_bom_id",
        string="Verteiler / Schaltschrank",
        store=True,
        readonly=True,
    )


class StockPickingSabPurchaseBridge(models.Model):
    _inherit = "stock.picking"

    sab_is_suite_receipt = fields.Boolean(
        string="SAB-P Wareneingang",
        compute="_compute_sab_purchase_context",
        store=True,
        index=True,
    )
    sab_project_ids = fields.Many2many(
        "project.project",
        relation="sab_stock_picking_project_rel",
        column1="picking_id",
        column2="project_id",
        string="SAB-P Projekte",
        compute="_compute_sab_purchase_context",
        store=True,
    )
    sab_source_cabinet_bom_ids = fields.Many2many(
        "sab.project.bom",
        relation="sab_stock_picking_cabinet_rel",
        column1="picking_id",
        column2="bom_id",
        string="Verteiler / Schaltschränke",
        compute="_compute_sab_purchase_context",
        store=True,
    )
    sab_supplier_delivery_note_number = fields.Char(
        string="Lieferanten-Lieferscheinnummer",
        copy=False,
        index=True,
    )
    sab_supplier_delivery_note_date = fields.Date(
        string="Lieferanten-Lieferscheindatum",
        copy=False,
    )
    sab_supplier_delivery_note_file = fields.Binary(
        string="Lieferanten-Lieferschein",
        attachment=True,
        copy=False,
    )
    sab_supplier_delivery_note_filename = fields.Char(
        string="Dateiname Lieferschein",
        copy=False,
    )
    sab_supplier_receipt_discrepancy = fields.Text(
        string="Interne Lieferabweichung / beschädigte oder falsche Ware",
        copy=False,
    )

    @api.depends(
        "move_ids.sab_purchase_requirement_id",
        "move_ids.sab_project_id",
        "move_ids.sab_source_cabinet_bom_id",
        "move_ids.purchase_line_id.order_id.sab_is_suite_order",
    )
    def _compute_sab_purchase_context(self):
        for picking in self:
            suite_moves = picking.move_ids.filtered(
                lambda move: move.purchase_line_id.order_id.sab_is_suite_order
            )
            picking.sab_is_suite_receipt = bool(suite_moves)
            picking.sab_project_ids = suite_moves.mapped("sab_project_id")
            picking.sab_source_cabinet_bom_ids = suite_moves.mapped(
                "sab_source_cabinet_bom_id"
            )


class AccountMoveLineSabPurchaseBridge(models.Model):
    _inherit = "account.move.line"

    sab_purchase_requirement_id = fields.Many2one(
        related="purchase_line_id.sab_purchase_requirement_id",
        string="SAB-P Materialposition",
        store=True,
        readonly=True,
    )
    sab_project_id = fields.Many2one(
        related="purchase_line_id.sab_project_id",
        string="SAB-P Projekt",
        store=True,
        readonly=True,
    )
    sab_source_cabinet_bom_id = fields.Many2one(
        related="purchase_line_id.sab_source_cabinet_bom_id",
        string="Verteiler / Schaltschrank",
        store=True,
        readonly=True,
    )


class AccountMoveSabPurchaseBridge(models.Model):
    _inherit = "account.move"

    sab_is_suite_vendor_bill = fields.Boolean(
        string="SAB-P Eingangsrechnung",
        compute="_compute_sab_purchase_context",
        store=True,
        index=True,
    )
    sab_purchase_order_ids = fields.Many2many(
        "purchase.order",
        relation="sab_account_move_purchase_order_rel",
        column1="account_move_id",
        column2="purchase_order_id",
        string="SAB-P Bestellungen",
        compute="_compute_sab_purchase_context",
        store=True,
    )
    sab_project_ids = fields.Many2many(
        "project.project",
        relation="sab_account_move_project_rel",
        column1="account_move_id",
        column2="project_id",
        string="SAB-P Projekte",
        compute="_compute_sab_purchase_context",
        store=True,
    )

    @api.depends(
        "invoice_line_ids.purchase_line_id.order_id.sab_is_suite_order",
        "invoice_line_ids.purchase_line_id.sab_project_id",
    )
    def _compute_sab_purchase_context(self):
        for move in self:
            purchase_lines = move.invoice_line_ids.mapped("purchase_line_id").filtered(
                lambda line: line.order_id.sab_is_suite_order
            )
            move.sab_purchase_order_ids = purchase_lines.mapped("order_id")
            move.sab_project_ids = purchase_lines._sab_material_requirements().mapped("project_id")
            move.sab_is_suite_vendor_bill = bool(purchase_lines)
