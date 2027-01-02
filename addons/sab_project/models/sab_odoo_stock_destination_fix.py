from collections import defaultdict

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError
from odoo.tools.misc import formatLang

from .sab_minimum_stock_transaction_gate import acquire_company_product_gates
from .sab_stock_ledger_gate import acquire_stock_ledger_gates


class SabWarehouseRequirement(models.Model):
    _inherit = "sab.purchase.requirement"

    sab_commission_picker_id = fields.Many2one(related="bom_id.picking_user_id", string="Zuständig")
    sab_commission_pending_qty = fields.Float(
        string="Noch offen", compute="_compute_sab_commission_quantities", digits=(16, 3))
    sab_commission_ready_qty = fields.Float(
        string="Für Entnahme reserviert", compute="_compute_sab_commission_quantities", digits=(16, 3),
        help="Für diese Position reserviert. Die Kommissionierliste prüft den freien Bestand aller ausgewählten Positionen gemeinsam.")

    @api.depends("quantity", "commissioned_quantity", "project_reserved_quantity", "state", "optional")
    def _compute_sab_commission_quantities(self):
        for line in self:
            pending = 0.0 if line.optional or line.state == "cancel" else max(
                line.quantity - line.commissioned_quantity, 0.0)
            line.sab_commission_pending_qty = pending
            line.sab_commission_ready_qty = min(max(line.project_reserved_quantity, 0.0), pending)

    def _sab_commission_warehouse(self):
        self.ensure_one()
        warehouse = self.odoo_purchase_order_id.picking_type_id.warehouse_id
        if not warehouse:
            warehouse = self.env["stock.warehouse"].sudo().search(
                [("company_id", "=", self.env.company.id)], limit=1)
        if not warehouse or warehouse.company_id != self.env.company:
            raise ValidationError(_("Bitte das Entnahmelager der aktuellen Firma prüfen."))
        return warehouse

    def _sab_commission_stock_qty(self, quantity):
        self.ensure_one()
        unit = self.odoo_product_id.uom_id
        return self._sab_check_stock_uoms(unit)._compute_quantity(quantity, unit, rounding_method="HALF-UP")

    def _sab_commission_extra_reservations(self, actual):
        """Only cover what is missing now, even when the printed plan was zero."""
        extra = {}
        if actual is not None:
            for req in self:
                delta = actual.get(req.id, 0) - req.sab_commission_ready_qty
                if delta > 1e-9:
                    extra[req] = delta
        return extra

    def _sab_commission_availability(self, actual):
        """Return one warning and the contributing requirements per source and variant.

        A shortage belongs to the whole selection, not the last cabinet in
        display order. Never choose a project to short automatically.
        """
        by_location = defaultdict(lambda: defaultdict(float))
        contributors = defaultdict(list)
        for req in self:
            qty = actual.get(req.id, 0) if actual is not None else req.sab_commission_ready_qty
            product = req.odoo_product_id
            if qty > 0 and product and product.is_storable:
                location = req._sab_commission_warehouse().lot_stock_id
                by_location[location][product] += req._sab_commission_stock_qty(qty)
                contributors[location, product].append(req.id)

        warnings = []
        affected = []

        def amount(value):
            return formatLang(self.env, value, digits=0 if float(value).is_integer() else 3)

        # SAB-P project reservations do not reserve Odoo quants. All cabinets
        # share the same pool of unallocated journal stock for a given product.
        extra = self._sab_commission_extra_reservations(actual)
        by_product = defaultdict(list)
        for req in extra:
            by_product[req.odoo_product_id].append(req)
        balances = defaultdict(float)
        if by_product:
            for product, unit, kind, qty in self.env["sab.stock.movement"]._read_group(
                    [("odoo_product_id", "in", [p.id for p in by_product])],
                    ["odoo_product_id", "unit", "movement_type"], ["quantity:sum"]):
                balances[product, unit] += qty if kind in ("receipt", "release") else -qty
        for product, rows in by_product.items():
            if not product or len({req.unit for req in rows}) != 1:
                raise ValidationError(_("Bitte Artikel und Einheit für %s prüfen.") % rows[0].name)
            needed = sum(extra[req] for req in rows)
            # Match the unit-specific stock plan as well as the journal's
            # product-wide limit. Never reinterpret e.g. metres as pieces.
            available = max(0, min(rows[0].warehouse_available, balances[product, rows[0].unit]))
            if needed > available + 1e-9:
                affected.extend(req.id for req in rows)
                warnings.append(_("%(article)s · SAB-P-Lager · zusätzlich benötigt %(need)s · "
                                  "frei %(free)s · fehlt %(missing)s %(unit)s") % dict(
                    article=product.display_name, need=amount(needed), free=amount(available),
                    missing=amount(needed - available), unit=rows[0]._sab_expected_odoo_uom().display_name))

        Quant = self.env["stock.quant"]
        for location, totals in by_location.items():
            # Batch Odoo's untracked quantity minus reservations. Tracked products
            # require Odoo's own per-lot calculation to handle negative lots.
            plain = [p.id for p in totals if p.tracking == "none"]
            free = {p.id: max(0, qty - reserved) for p, qty, reserved in Quant._read_group(
                [("location_id", "child_of", location.id), ("product_id", "in", plain)],
                ["product_id"], ["quantity:sum", "reserved_quantity:sum"])} if plain else {}
            insufficient = {}
            for product, demand in totals.items():
                available = (free.get(product.id, 0) if product.tracking == "none"
                             else Quant._get_available_quantity(product, location))
                if product.uom_id.compare(demand, available) > 0:
                    insufficient[product] = available
            if not insufficient:
                continue
            # Only show visible, still open transfer references. A reservation
            # could be for another project and is never released by this check.
            references = defaultdict(set)
            reservations = self.env["stock.move.line"].search([
                ("company_id", "=", self.env.company.id), ("location_id", "child_of", location.id),
                ("product_id", "in", [p.id for p in insufficient]), ("quantity", ">", 0),
                ("state", "in", ("assigned", "partially_available")), ("picking_id", "!=", False)])
            for row in reservations:
                if row.picking_id.has_access("read"):
                    references[row.product_id.id].add(row.picking_id.name)

            for product, available in insufficient.items():
                affected.extend(contributors[location, product])
                demand = totals[product]
                unit = product.uom_id
                message = _("%(article)s · %(location)s · benötigt %(need)s · frei %(free)s · fehlt %(missing)s %(unit)s") % dict(
                    article=product.display_name, location=location.display_name, need=amount(demand),
                    free=amount(available), missing=amount(unit.round(demand - available)), unit=unit.display_name)
                refs = sorted(references[product.id])
                if refs:
                    message += _(" · Reserviert für %s") % ", ".join(refs)
                warnings.append(message)
        if not warnings:
            return False, []
        warning = "\n".join([_("Freier Lagerbestand reicht nicht für die gemeinsame Entnahme."), *warnings,
                          _("Bitte Lagerbestand und Reservierungen prüfen. Nur die tatsächlich entnommenen "
                            "Mengen je Verteiler eintragen. Bei keiner Entnahme 0 eingeben. Restmengen bleiben offen.")])
        return warning, list(dict.fromkeys(affected))

    def action_sab_take_commissioning(self):
        self.ensure_one()
        self.check_access("read")
        package = self.bom_id
        package._sab_lock_commissioning_packages()
        if package.picking_user_id:
            raise ValidationError(_("Die Kommissionierung wurde bereits übernommen. Bitte neu laden."))
        package.write({"picking_user_id": self.env.uid})
        package.action_assign_picking()
        return {"type": "ir.actions.client", "tag": "reload"}

    def action_sab_commission_selection(self):
        # Old bookmarks and cached list buttons must also open the print step.
        return self.action_sab_prepare_commission_batch()



class SabProjectBomOdoo19ProductionLocation(models.Model):
    _inherit = "sab.project.bom"

    def _sab_check_standard_commissioning_user(self):
        self.ensure_one()
        if (self.env.is_superuser() or self.env.user.has_group("base.group_system")
                or self.env.user.has_group("sab_project.group_sab_warehouse")):
            return True
        raise AccessError(_("Nur das Lager darf die Entnahme buchen."))

    def _sab_lock_commissioning_packages(self):
        self.check_access("write")
        for package in self:
            package._sab_check_standard_commissioning_user()
        self.env.cr.execute("SELECT id FROM sab_project_bom WHERE id IN %s ORDER BY id FOR UPDATE",
                            [tuple(self.ids)])
        self.invalidate_recordset()
        for package in self:
            if (package.bom_scope != "procurement" or package.state != "released"
                    or package.purchase_release_state != "released"
                    or package.order_id.sudo().company_id != self.env.company):
                raise ValidationError(_("Nur freigegebene Beschaffungspakete der aktuellen Firma sind zulässig."))
        self._sab_assert_material_ready()

    def action_complete_picking(self):
        self.ensure_one()
        with self.env.cr.savepoint():
            return self._sab_commission_requirements()

    def _sab_locked_commission_lines(self, selected=None):
        self._sab_lock_commissioning_packages()
        self._sab_require_prepick_closed()
        requirements = self.purchase_requirement_ids
        if not requirements:
            raise ValidationError(_("Kein Materialbedarf für die Kommissionierung vorhanden."))
        self.env.cr.execute("SELECT id FROM sab_purchase_requirement WHERE id IN %s ORDER BY id FOR UPDATE",
                            [tuple(requirements.ids)])
        requirements.invalidate_recordset()
        requirements = requirements.filtered(lambda r: r.state != "cancel" and not r.optional
                                             and not r.bom_line_id.sab_material_removed)
        if selected is not None and selected - requirements:
            raise ValidationError(_("Die Auswahl ist nicht mehr aktuell. Bitte neu laden."))
        candidates = requirements if selected is None else selected
        candidates._sab_check_bom_source()
        # Lock both ledgers before reading any reservation. Their write fences
        # also reject stale transactions under PostgreSQL repeatable read.
        products = candidates.odoo_product_id.ids
        if products:
            acquire_company_product_gates(self.env.cr, [(self.env.company.id, pid) for pid in products])
            acquire_stock_ledger_gates(self.env.cr, [("native", pid) for pid in products])
        candidates.invalidate_recordset()
        return requirements, candidates

    def _sab_post_commission_selection(self, selected=None, batch=None):
        requirements, candidates = self._sab_locked_commission_lines(selected)
        if batch:
            quantities = batch.line_ids._booking_quantities(batch)
            ready = candidates.filtered(lambda r: r.id in quantities)
        else:
            if candidates.sab_commission_batch_id:
                raise ValidationError(_("Diese Positionen stehen bereits auf einer Kommissionierliste. "
                                        "Bitte die bestehende Liste im Lager öffnen."))
            quantities = None
            ready = candidates.filtered(lambda r: r.sab_commission_ready_qty > 1e-9)
        if not ready:
            raise ValidationError(_("Für die Auswahl ist keine reservierte Restmenge verfügbar."))
        warning, _affected = ready._sab_commission_availability(quantities)
        if warning:
            raise ValidationError(warning)
        if batch:
            # The normal commission bridge releases the exact reservation before
            # issuing the goods. Reserve only the shortfall under the same locks
            # and savepoint, never create a receipt or change the printed plan.
            extra = ready._sab_commission_extra_reservations(quantities)
            if extra:
                self.env["sab.stock.movement"].with_context({}).create([{
                    **req._movement_product_values(), "movement_type": "reserve",
                    "quantity": qty, "unit": req.unit, "project_id": req.project_id.id,
                    "source_cabinet_bom_id": req.source_cabinet_bom_id.id,
                    "purchase_requirement_id": req.id,
                    "note": _("Zusätzliche Reservierung für Kommissionierliste %s") % batch.name,
                } for req, qty in extra.items()])
        created_pickings = self.env["stock.picking"]
        before = {r.id: r.commissioned_quantity for r in ready}
        by_package = requirements.grouped("bom_id")
        for package in ready.bom_id.sorted("id"):
            if not package.picking_user_id:
                if not batch:
                    raise ValidationError(_("Bitte zuerst die Kommissionierung des Pakets übernehmen."))
                package.write({"picking_user_id": self.env.uid})
            package_lines = by_package[package]
            created_pickings |= package._sab_post_reserved_lines(
                package_lines, ready & package_lines, actual=quantities)
        if batch:
            ready.invalidate_recordset()
            if any(abs(r.commissioned_quantity - before[r.id] - quantities[r.id]) > 1e-9 for r in ready):
                raise ValidationError(_("Die gebuchten Entnahmen stimmen nicht mit der Liste überein."))
        return created_pickings

    def _sab_commission_requirements(self, selected=None):
        created_pickings = self._sab_post_commission_selection(selected)
        return {
            "type": "ir.actions.act_window",
            "name": _("Gebuchte Kommissionierungen"),
            "res_model": "stock.picking",
            "view_mode": "list,form",
            "domain": [("id", "in", created_pickings.ids)],
            "context": {"create": False},
            "target": "current",
        }

    def _sab_post_reserved_lines(self, requirements, selected, actual=None):
        self.ensure_one()
        quantities = {}
        for requirement in selected:
            if not requirement.odoo_product_id:
                raise ValidationError(_("Für %s fehlt das Odoo-Produkt.") % requirement.name)
            quantities[requirement] = (actual[requirement.id] if actual is not None
                                       else requirement.sab_commission_ready_qty)

        grouped = defaultdict(dict)
        for requirement, quantity in quantities.items():
            grouped[requirement._sab_commission_warehouse()][requirement] = quantity

        destination = self.env["stock.location"].sudo().search(
            [
                ("usage", "=", "production"),
                ("company_id", "in", [False, self.env.company.id]),
            ],
            order="company_id desc, id",
            limit=1,
        )
        if not destination:
            self.env.company.sudo()._create_production_location()
            destination = self.env["stock.location"].sudo().search(
                [
                    ("usage", "=", "production"),
                    ("company_id", "=", self.env.company.id),
                ],
                limit=1,
            )
        if not destination:
            raise ValidationError(
                "Für die Firma ist kein Odoo-Produktionslagerort eingerichtet."
            )

        created_pickings = self.env["stock.picking"]
        for warehouse, warehouse_quantities in grouped.items():
            warehouse._sab_ensure_commissioning_picking_type()
            picking_type = self.env["stock.picking.type"].search(
                [
                    ("code", "=", "internal"),
                    ("warehouse_id", "=", warehouse.id),
                ],
                limit=1,
            )
            if not picking_type:
                raise ValidationError(
                    f"Für das Lager {warehouse.display_name} fehlt eine interne "
                    "Vorgangsart zur Kommissionierung."
                )

            picking = self.env["stock.picking"].create(
                {
                    "picking_type_id": picking_type.id,
                    "location_id": warehouse.lot_stock_id.id,
                    "location_dest_id": destination.id,
                    "origin": self.procurement_reference or self.name,
                    "sab_is_suite_commissioning": True,
                    "sab_procurement_bom_id": self.id,
                    "sab_picking_user_id": self.env.uid if actual is not None else self.picking_user_id.id,
                }
            )
            created_pickings |= picking

            moves = self.env["stock.move"]
            for requirement, quantity in warehouse_quantities.items():
                product = requirement.odoo_product_id
                move_quantity = requirement._sab_commission_stock_qty(quantity)
                move = self.env["stock.move"].create(
                    {
                        "product_id": product.id,
                        "product_uom_qty": move_quantity,
                        "product_uom": product.uom_id.id,
                        "location_id": warehouse.lot_stock_id.id,
                        "location_dest_id": destination.id,
                        "picking_id": picking.id,
                        "company_id": self.env.company.id,
                        "sab_purchase_requirement_id": requirement.id,
                        "sab_project_id": requirement.project_id.id or False,
                        "sab_procurement_bom_id": self.id,
                        "sab_source_cabinet_bom_id": (
                            requirement.source_cabinet_bom_id.id or False
                        ),
                    }
                )
                moves |= move

            moves._action_confirm()._action_assign()
            for move in moves:
                if move.product_uom.compare(
                    move.quantity,
                    move.product_uom_qty,
                ) != 0:
                    raise ValidationError(_("%(article)s in %(location)s – nur %(got)s von %(need)s %(unit)s "
                                            "reserviert. Keine Entnahme gebucht. Bitte die Liste neu laden.")
                                          % dict(article=move.product_id.display_name, location=move.location_id.display_name,
                                                 got=move.quantity, need=move.product_uom_qty, unit=move.product_uom.display_name))
                move.picked = True
            result = picking.with_context(skip_backorder=True).button_validate()
            if result is not True and isinstance(result, dict):
                raise ValidationError(
                    "Die Odoo-Kommissionierung konnte nicht ohne zusätzlichen "
                    "Dialog abgeschlossen werden. Bitte den Vorgang im geöffneten "
                    "Warenausgang prüfen."
                )

        requirements.invalidate_recordset()
        all_done = all(
            (requirement.commissioned_quantity or 0.0)
            >= (requirement.quantity or 0.0) - 1e-9
            for requirement in requirements
        )
        self.write(
            {
                "picking_state": "done" if all_done else "partial",
                "picking_completed_at": fields.Datetime.now(),
                "picking_completed_by_id": self.env.user.id,
            }
        )
        if not all_done:
            return created_pickings
        model_id = self.env["ir.model"]._get_id(self._name)
        activities = self.env["mail.activity"].search(
            [
                ("res_model_id", "=", model_id),
                ("res_id", "=", self.id),
                ("summary", "=", "Material kommissionieren"),
            ]
        )
        if activities:
            activities.sudo().unlink()

        return created_pickings
