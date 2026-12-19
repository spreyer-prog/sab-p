from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError

from .sab_stock_ledger_gate import acquire_stock_ledger_gates


class SabStockMovement(models.Model):
    _name = "sab.stock.movement"
    _description = "SAB-P Lagerbewegung"
    _order = "movement_date desc, id desc"

    name = fields.Char(string="Beleg", required=True, readonly=True, copy=False)
    product_id = fields.Many2one(
        comodel_name="sab.product",
        string="Produkt (Altbestand)",
        required=False,
        ondelete="restrict",
        index=True,
    )
    odoo_product_id = fields.Many2one(
        "product.product",
        string="Produkt",
        required=False,
        ondelete="restrict",
        index=True,
    )
    product_name = fields.Char(
        string="Produktbezeichnung",
        compute="_compute_product_name",
    )
    movement_type = fields.Selection(
        selection=[
            ("receipt", "Zugang"),
            ("issue", "Entnahme"),
            ("reserve", "Reservierung"),
            ("release", "Reservierung freigeben"),
        ],
        string="Bewegungsart",
        required=True,
        index=True,
    )
    quantity = fields.Float(string="Menge", required=True, digits=(16, 3))
    unit = fields.Selection(
        selection=[
            ("pcs", "Stück"),
            ("m", "Meter"),
            ("kg", "kg"),
            ("min", "Minute"),
            ("h", "Stunde"),
            ("flat", "Pauschal"),
        ],
        string="Einheit",
        required=True,
        default="pcs",
    )
    unit_cost = fields.Float(
        string="Bewertungs-EK",
        digits=(16, 4),
        readonly=True,
        copy=False,
    )
    total_value = fields.Float(
        string="Bewegungswert",
        digits=(16, 4),
        compute="_compute_total_value",
        store=True,
    )
    project_id = fields.Many2one(
        comodel_name="project.project",
        string="Projekt / Kommission",
        ondelete="set null",
        index=True,
    )
    purchase_requirement_id = fields.Many2one(
        comodel_name="sab.purchase.requirement",
        string="Einkaufsbedarf",
        ondelete="set null",
        index=True,
    )
    purchase_order_line_id = fields.Many2one(
        "sab.purchase.order.line",
        string="Bestellposition",
        ondelete="set null",
        index=True,
    )
    movement_date = fields.Datetime(
        string="Buchungszeitpunkt",
        required=True,
        readonly=True,
        default=fields.Datetime.now,
    )
    user_id = fields.Many2one(
        comodel_name="res.users",
        string="Gebucht von",
        required=True,
        readonly=True,
        default=lambda self: self.env.user,
    )
    note = fields.Char(string="Bemerkung")

    def init(self):
        """Backfill the normal Odoo product on all legacy stock movements."""
        self.env.cr.execute(
            """
            UPDATE sab_stock_movement movement
               SET odoo_product_id = product.odoo_product_id
              FROM sab_product product
             WHERE movement.product_id = product.id
               AND movement.odoo_product_id IS NULL
               AND product.odoo_product_id IS NOT NULL
            """
        )

    @api.depends("product_id", "odoo_product_id")
    def _compute_product_name(self):
        for record in self:
            record.product_name = (
                record.odoo_product_id.display_name
                if record.odoo_product_id
                else record.product_id.display_name
                if record.product_id
                else ""
            )

    @api.depends("quantity", "unit_cost")
    def _compute_total_value(self):
        for record in self:
            record.total_value = (record.quantity or 0.0) * (record.unit_cost or 0.0)

    @api.constrains("product_id", "odoo_product_id")
    def _check_product_reference(self):
        for record in self:
            if not (record.product_id or record.odoo_product_id):
                raise ValidationError(
                    _("Eine Lagerbewegung benötigt ein gültiges Produkt.")
                )

    @api.constrains("quantity", "unit_cost")
    def _check_values(self):
        from math import isfinite

        for record in self:
            if not isfinite(record.quantity) or record.quantity <= 0:
                raise ValidationError(
                    _("Lagerbewegungen benötigen eine endliche Menge größer 0.")
                )
            if (not isfinite(record.unit_cost) or record.unit_cost < 0
                    or not isfinite(record.quantity * record.unit_cost)):
                raise ValidationError(_("Der Bewertungs-EK und Bewegungswert müssen endlich und nichtnegativ sein."))

    @api.model
    def _stock_domain(self, legacy_product=False, odoo_product=False):
        if odoo_product:
            return [("odoo_product_id", "=", odoo_product.id)]
        return [("product_id", "=", legacy_product.id)]

    @api.model_create_multi
    def create(self, vals_list):
        if not vals_list:
            return super().create([])
        # Lock every affected journal identity in a canonical order before
        # reading balances, including singleton and mixed-product batches.
        # The journal's stock domain is global, not company-scoped.
        with self.env.cr.savepoint():
            resolved = [self._sab_resolve_stock_movement_identity(vals) for vals in vals_list]
            acquire_stock_ledger_gates(self.env.cr, [
                ('native', native.id) if native else ('legacy', legacy.id)
                for _, legacy, native in resolved
            ])
            created = self.browse()
            for vals, legacy, native in resolved:
                created += super().create([
                    self._sab_prepare_stock_movement_values(vals, (legacy, native))
                ])
            return created

    def _sab_resolve_stock_movement_identity(self, incoming):
        LegacyProduct = self.env["sab.product"]
        OdooProduct = self.env["product.product"]

        vals = dict(incoming)
        # Validate the effective ORM values, including defaults supplied by a
        # form/context, before acquiring the journal identity fence.
        scoped_fields = ("movement_type", "quantity", "product_id", "odoo_product_id",
                         "project_id", "purchase_requirement_id", "source_cabinet_bom_id", "unit")
        missing = [name for name in scoped_fields if name not in vals]
        if missing:
            try:
                defaults = self.default_get(missing)
            except (TypeError, ValueError, OverflowError) as error:
                raise ValidationError(_("Ungültige Vorgabewerte der Lagerbewegung.")) from error
            vals.update({name: value for name, value in defaults.items()
                         if name in missing})
        legacy = LegacyProduct.browse(vals.get("product_id")).exists()
        odoo_product = OdooProduct.browse(vals.get("odoo_product_id")).exists()
        if ((vals.get("product_id") and not legacy)
                or (vals.get("odoo_product_id") and not odoo_product)):
            raise ValidationError(_("Das angegebene Produkt der Lagerbewegung existiert nicht."))
        if legacy and odoo_product and legacy.odoo_product_id != odoo_product:
            raise ValidationError(_("Die Produktreferenzen der Lagerbewegung widersprechen sich."))

        if not odoo_product and legacy and legacy.odoo_product_id:
            odoo_product = legacy.odoo_product_id
        if not legacy and odoo_product:
            legacy = LegacyProduct.search(
                [("odoo_product_id", "=", odoo_product.id)], limit=1
            )
            if legacy:
                vals["product_id"] = legacy.id
        if not (legacy or odoo_product):
            raise ValidationError(
                _("Für die Lagerbewegung ist ein gültiges Produkt erforderlich.")
            )
        # Freeze the exact checked identities against subsequent ORM defaults.
        vals.update(product_id=legacy.id if legacy else False,
                    odoo_product_id=odoo_product.id if odoo_product else False)
        return vals, legacy, odoo_product

    def _sab_prepare_stock_movement_values(self, incoming, identity=None):
        Movement = self.env["sab.stock.movement"]
        if identity is None:
            vals, legacy, odoo_product = self._sab_resolve_stock_movement_identity(incoming)
        else:
            vals = dict(incoming)
            legacy, odoo_product = identity

        from math import isfinite

        try:
            qty = float(vals.get("quantity") or 0.0)
        except (TypeError, ValueError, OverflowError) as error:
            raise ValidationError(_("Ungültige Menge der Lagerbewegung.")) from error
        if not isfinite(qty) or qty <= 0:
            raise ValidationError(_("Lagerbewegungen benötigen eine endliche Menge größer 0."))
        vals["quantity"] = qty
        movement_type = vals.get("movement_type")
        if movement_type in ("reserve", "release"):
            requirement_id = vals.get("purchase_requirement_id") or False
            project_id = vals.get("project_id") or False
            cabinet_id = vals.get("source_cabinet_bom_id") or False
            unit = vals.get("unit", "pcs")
            if not unit:
                raise ValidationError(_("Eine Lagerreservierung benötigt eine gültige Einheit."))
            # Missing values are deliberately fixed to the checked scope so
            # later ORM defaults cannot introduce a different allocation.
            vals.update(project_id=project_id, purchase_requirement_id=requirement_id,
                        source_cabinet_bom_id=cabinet_id, unit=unit)
            if requirement_id:
                requirement = self.env["sab.purchase.requirement"].browse(requirement_id).exists()
                if not requirement:
                    raise ValidationError(_("Der Einkaufsbedarf der Lagerreservierung existiert nicht."))
                requirement.check_access("read")
                if (requirement.project_id.id != project_id
                        or (cabinet_id and requirement.source_cabinet_bom_id.id != cabinet_id)):
                    raise ValidationError(_("Projekt und Verteiler der Lagerreservierung stimmen nicht mit dem Einkaufsbedarf überein."))
                if movement_type == "reserve":
                    req_legacy, req_product = requirement._stock_identity()
                    if (not (req_legacy or req_product) or requirement.unit != unit
                            or (req_product and req_product != odoo_product)
                            or (not req_product and req_legacy != legacy)
                            or (legacy and legacy.odoo_product_id and legacy.odoo_product_id != odoo_product)):
                        raise ValidationError(_("Artikel oder Einheit der Lagerreservierung stimmen nicht mit dem Einkaufsbedarf überein."))
        existing = Movement.search(
            self._stock_domain(legacy, odoo_product)
        )
        receipts = existing.filtered(lambda m: m.movement_type == "receipt")
        issues = existing.filtered(lambda m: m.movement_type == "issue")
        on_hand = sum(receipts.mapped("quantity")) - sum(issues.mapped("quantity"))
        reserved = (
            sum(existing.filtered(lambda m: m.movement_type == "reserve").mapped("quantity"))
            - sum(existing.filtered(lambda m: m.movement_type == "release").mapped("quantity"))
        )
        available = on_hand - reserved
        inventory_value = sum(receipts.mapped("total_value")) - sum(issues.mapped("total_value"))
        if not all(isfinite(value) for value in (on_hand, reserved, available, inventory_value)):
            raise ValidationError(_("Die Lagerhistorie enthält ungültige Mengen oder Werte. Bitte vor einer weiteren Buchung prüfen."))

        if movement_type == "issue" and qty > available + 1e-9:
            raise ValidationError(
                _(
                    "Die Entnahme überschreitet den frei verfügbaren Lagerbestand. "
                    "Reservierte Mengen müssen zuerst freigegeben werden."
                )
            )
        if movement_type == "reserve" and qty > available + 1e-9:
            raise ValidationError(
                _("Die Reservierung überschreitet den verfügbaren Lagerbestand.")
            )
        if movement_type == "release" and qty > reserved + 1e-9:
            raise ValidationError(
                _(
                    "Es kann nicht mehr Reservierung freigegeben werden als vorhanden ist."
                )
            )

        if movement_type == "release":
            # The global reserved balance is not a permission to release
            # another project/UV's stock. For requirement-bound entries the
            # stable demand ID is authoritative even for older rows where the
            # redundant cabinet field was not stored. Unbound entries require
            # an exact project, cabinet and unit match instead.
            own = existing.filtered(lambda row:
                row.purchase_requirement_id.id == requirement_id
                and row.project_id.id == project_id and row.unit == unit
                and (requirement_id or row.source_cabinet_bom_id.id == cabinet_id))
            own_reserved = (sum(own.filtered(lambda row: row.movement_type == "reserve").mapped("quantity"))
                            - sum(own.filtered(lambda row: row.movement_type == "release").mapped("quantity")))
            if qty > own_reserved + 1e-9:
                raise ValidationError(_("Die Freigabe überschreitet die Reservierung des zugeordneten Projekts, Verteilers oder Einkaufsbedarfs."))

        if movement_type == "issue" and "unit_cost" not in vals:
            vals["unit_cost"] = inventory_value / on_hand if on_hand else 0.0
        elif movement_type in ("reserve", "release"):
            vals["unit_cost"] = 0.0
        elif "unit_cost" not in vals:
            try:
                vals["unit_cost"] = self.default_get(["unit_cost"]).get("unit_cost", 0.0)
            except (TypeError, ValueError, OverflowError) as error:
                raise ValidationError(_("Ungültiger Bewertungs-EK der Lagerbewegung.")) from error
        try:
            cost = float(vals.get("unit_cost") or 0.0)
        except (TypeError, ValueError, OverflowError) as error:
            raise ValidationError(_("Ungültiger Bewertungs-EK der Lagerbewegung.")) from error
        if not isfinite(cost) or cost < 0 or not isfinite(qty * cost):
            raise ValidationError(_("Der Bewertungs-EK und Bewegungswert müssen endlich und nichtnegativ sein."))
        vals["unit_cost"] = cost

        vals.setdefault(
            "name",
            self.env["ir.sequence"].next_by_code("sab.stock.movement")
            or _("Lagerbewegung"),
        )
        return vals

    def write(self, vals):
        protected = {
            "product_id",
            "odoo_product_id",
            "movement_type",
            "quantity",
            "unit",
            "unit_cost",
            "movement_date",
            "purchase_requirement_id",
            "purchase_order_line_id",
            "project_id",
            "source_cabinet_bom_id",
            "user_id",
        }
        if protected.intersection(vals):
            raise ValidationError(
                _("Gebuchte Lagerbewegungen dürfen nicht nachträglich verändert werden.")
            )
        return super().write(vals)

    def unlink(self):
        raise ValidationError(
            _("Gebuchte Lagerbewegungen dürfen nicht gelöscht werden. Erfassen Sie eine Gegenbuchung.")
        )


class SabStockLedgerGate(models.Model):
    _name = 'sab.stock.ledger.gate'
    _description = 'SAB-P Lagerjournal – interne Transaktionssperre'
    _log_access = False

    identity_kind = fields.Selection([('legacy', 'Altprodukt'), ('native', 'Odoo-Produkt')],
                                     required=True, readonly=True)
    product_snapshot_id = fields.Integer(required=True, readonly=True)
    flip = fields.Boolean(required=True, readonly=True, default=False)
    _unique_identity = models.Constraint(
        'UNIQUE(identity_kind, product_snapshot_id)', 'Lagerjournalsperre bereits vorhanden.')

    @api.model_create_multi
    def create(self, vals_list):
        raise AccessError('Interne Lagerjournalsperren sind nicht direkt bearbeitbar.')

    def write(self, vals):
        raise AccessError('Interne Lagerjournalsperren sind nicht direkt bearbeitbar.')

    @api.ondelete(at_uninstall=False)
    def _unlink_ledger_gate(self):
        raise AccessError('Interne Lagerjournalsperren dürfen nicht gelöscht werden.')
