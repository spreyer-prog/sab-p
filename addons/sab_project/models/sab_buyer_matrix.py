"""One grid per handed-over request, using the existing allocation and extra material workflows."""
from collections import Counter, defaultdict
from math import isfinite

from odoo import Command, _, fields, models
from odoo.exceptions import ValidationError

from .sab_bom_material_control import _REVIEWED_NTG, _purchaser
from .sab_material_logic import fingerprint, material_key
from .sab_material_matrix import matrix_data
from .sab_material_matrix_costs import _amount
from .sab_free_stock_aggregation import _SPECIAL, order_has_booking_history
from .sab_minimum_stock_native_ordering import apply_native_shared_topup
from .sab_native_stock_extra import (
    _check_extra_article, _check_project_extra_target, _check_purchase_ntg_review,
    _check_stock_source, _extra_delivery_at, _ledger_unit,
)
from .sab_purchase_line_assignment_guard import _lock_requirement_identities
from .sab_technical_matrix import _number
from .sab_technical_matrix_diff import cabinet_review, technical_decisions, validate_edits


def _total(rows):
    value = _amount(rows, False)
    return float(value) if value is not None else None


def _editable_ntg(line):
    """Only unpriced extras still belonging to the open internal revision."""
    if line.sab_extra_material_usage != "ntg" and not line.sab_purchase_ntg_revision_id:
        return True
    # Inspect the commercial status without granting sales access to purchasing.
    source = line.sudo()
    origin = source.bom_id.order_id
    review = source.sab_purchase_ntg_revision_id
    if (source.sab_extra_material_usage != "ntg" or not review or not review.sab_purchase_ntg_review
            or source.source_cabinet_line_id.sab_extra_material_usage != "ntg"
            or origin.sab_purchase_ntg_open_review_id != review or review.sab_purchase_ntg_no_bill_at
            or source.sab_purchase_ntg_calculation_ids):
        return False
    try:
        _check_purchase_ntg_review(origin, review)
    except ValidationError:
        return False
    return True


def _draft_open(order, company):
    return bool(order.state == "draft" and order.sab_is_suite_order and order.company_id == company
                and not (order.sab_order_sent_at or order.sab_order_dispatch_state
                         or order.sab_order_mail_id or order.sab_order_digest or order.date_approve
                         or order.sab_supplier_confirmation_state != "none"
                         or order.sab_supplier_confirmation_number or order.sab_supplier_confirmation_date
                         or order.sab_supplier_confirmation_file or order_has_booking_history(order)))


def extra_drafts(package, articles, *, lock=False):
    """Only reuse an unambiguous draft already sourcing this exact package."""
    if not articles:
        return {}
    package.ensure_one()
    suppliers = articles.supplier_id
    orders = package.purchase_requirement_ids.odoo_purchase_order_id.filtered(
        lambda o: o.state == "draft" and o.sab_supplier_id in suppliers)
    if orders and lock:
        orders._sab_lock_membership_heads()
        orders.invalidate_recordset()
        orders.order_line._sab_lock_membership_change()
        orders.order_line.invalidate_recordset()
    candidates = defaultdict(list)
    for order in orders:
        warehouse = order.picking_type_id.warehouse_id
        if (_draft_open(order.sudo(), package.env.company)
                and order.sab_supplier_id in suppliers and order.partner_id == order.sab_supplier_id.partner_id
                and package in order.sab_procurement_bom_ids and package.project_id in order.sab_project_ids
                and warehouse and order.picking_type_id == warehouse.in_type_id and not order.dest_address_id
                and order.picking_type_id.default_location_dest_id == warehouse.lot_stock_id
                and order.currency_id == order.company_id.currency_id):
            candidates[order.sab_supplier_id.id].append(order)
    return {supplier: rows[0] for supplier, rows in candidates.items() if len(rows) == 1}


def append_extra_shortages(requirements, targets):
    """Bind the existing demand once. Never duplicate its BOM, NTG or reservation."""
    if not requirements:
        return
    requirements._sab_check_standard_purchase_user()
    _lock_requirement_identities(requirements)
    if requirements._sab_standard_purchase_requirements() != requirements:
        raise ValidationError(_("Zusatzbedarf geändert. Bitte Kosten erneut prüfen."))
    orders = requirements.env["purchase.order"].browse(sorted({targets[r.id].id for r in requirements}))
    orders.check_access("write")
    orders._sab_check_purchase_action_user()
    orders._sab_check_order_vendor()
    orders._sab_check_bound_purchase_sources()
    route = apply_native_shared_topup(requirements)
    values = []
    compatible = defaultdict(set)
    for req in requirements:
        order, article = targets[req.id], req.supplier_product_id
        if (not _draft_open(order.sudo(), req.env.company) or req.odoo_purchase_line_id
                or req.purchase_order_line_id or req.quantity_to_order_manual
                or req.bom_line_id.sab_extra_material_usage not in ("internal", "ntg")
                or req.quantity_to_order <= 0 or (route and order.picking_type_id.id != route)
                or abs(req.quantity_to_order - req.shortage_quantity) > 1e-8):
            raise ValidationError(_("Zusatzbedarf oder Bestellentwurf geändert. Bitte Kosten erneut prüfen."))
        _check_project_extra_target(order, req.bom_id, req.source_cabinet_bom_id)
        _check_stock_source(order, article, req.odoo_product_id)
        planned = _extra_delivery_at(article, False)
        # A matrix addition has no user-entered time. Adopt a single existing
        # delivery slot on that day, without changing any prior requested date.
        prior = order.order_line.filtered(lambda line: line.date_planned
            and line.date_planned.date() == planned.date() and line.price_unit == req.unit_purchase_price
            and not line.discount and line.sab_purchase_requirement_id.supplier_product_id == article
            and line.sab_purchase_requirement_id.bom_id == req.bom_id
            and line.sab_extra_material_usage in ("internal", "ntg") and _draft_editable(line))
        timestamps = set(prior.mapped("date_planned"))
        if len(timestamps) == 1:
            planned = timestamps.pop()
            compatible[order.id].update(prior.ids)
        values.append(dict(order_id=order.id, product_id=req.odoo_product_id.id,
                           product_uom_id=req.odoo_product_id.uom_id.id, product_qty=req.quantity_to_order,
                           price_unit=req.unit_purchase_price, discount=0.0,
                           name=req._sab_native_supplier_line_description(order.partner_id),
                           date_planned=planned, sab_purchase_requirement_id=req.id))
    env = requirements.env
    lines = env["purchase.order.line"].with_context({}, lang=env.lang,
        allowed_company_ids=[env.company.id]).create(values)
    orders.invalidate_recordset(["order_line"])
    for line in lines:
        compatible[line.order_id.id].add(line.id)
    for order in orders:
        if len(compatible[order.id]) > 1:
            order._sab_consolidate_material_lines(only_line_ids=sorted(compatible[order.id]))
    orders._sab_check_bound_purchase_sources()
    amounts = {part.requirement_id.id: part.quantity for part in requirements.odoo_purchase_line_id._sab_allocation_rows()}
    if any(r.odoo_purchase_order_id != targets[r.id] or amounts.get(r.id) != r.quantity_to_order
            or r.odoo_purchase_line_id.price_unit != r.unit_purchase_price for r in requirements):
        raise ValidationError(_("Die Bestellpositionen stimmen nicht mit dem freigegebenen Zusatzbedarf überein."))


def _draft_terms(line):
    """Preserve native commercial conditions, not volatile line or approval IDs."""
    vals = dict(order_id=line.order_id.id, sequence=line.sequence, product_id=line.product_id.id,
                product_uom_id=line.product_uom_id.id, name=line.name, date_planned=line.date_planned,
                price_unit=line.price_unit, discount=line.discount)
    for name in ("tax_ids", "taxes_id"):
        if name in line._fields:
            vals[name] = [Command.set(line[name].ids)]
    for name in ("product_description_variants", "propagate_cancel"):
        if name in line._fields:
            vals[name] = line[name]
    return vals


def _draft_editable(line):
    # Reject non-standard procurements that cannot safely be rebuilt.
    return bool(line.sab_material_allocation_tracked and line.sab_purchase_requirement_id
                and not line.display_type and line.product_uom_id == line.product_id.uom_id
                and not any(line[name] for name in _SPECIAL if name in line._fields)
                and not (line.sab_supplier_confirmed_quantity or line.sab_supplier_confirmed_price
                         or line.sab_supplier_zero_quantity_confirmed or line.sab_supplier_zero_price_confirmed
                         or line.sab_supplier_confirmed_delivery_date))


def _create_draft_shares(model, terms, values):
    if not values:
        return model
    created = model.create(values)
    created.flush_recordset()
    for row, vals in zip(created, values, strict=True):
        if _draft_terms(row) != {key: vals[key] for key in terms} or row.product_qty != vals["product_qty"]:
            raise ValidationError(_("Die Bestellkonditionen haben sich geändert. Bitte den Entwurf prüfen."))
    return created


def _restore_drafts(drafts, edits, env):
    """Rebuild only affected native lines on the same locked, unsent order.

    Work from allocation identities. Untouched project shares and any free-stock
    share retain their exact quantities, including manual adjustments. Additions
    are handled separately after recalculating the actual stock shortages.
    """
    if not drafts:
        return
    Line = env["purchase.order.line"].with_context({}, lang=env.lang, allowed_company_ids=[env.company.id])
    recalc = env["sab.purchase.requirement"]
    grouped = []
    for order, terms, shares in drafts:
        fixed, revised = [], []
        for req, stock_id, qty, old_qty, old_price in shares:
            vals = dict(terms, product_qty=qty)
            if req:
                vals["sab_purchase_requirement_id"] = req.id
                if req.bom_line_id.id in edits:
                    if req.state == "cancel":
                        continue
                    if req.unit_purchase_price != old_price:
                        if terms["discount"]:
                            raise ValidationError(_("Bitte zuerst den zusätzlichen Rabatt im Bestellentwurf klären."))
                        vals["price_unit"] = req.unit_purchase_price
                    if req.quantity != old_qty:
                        if req.quantity_to_order > 0:
                            recalc |= req
                            revised.append((req, vals))
                        continue
            else:
                vals["sab_free_stock_article_id"] = stock_id
            fixed.append(vals)
        # The shared minimum-stock calculation must already see all fixed
        # stock and project commitments or it could add the same top-up twice.
        grouped.append((order, terms, _create_draft_shares(Line, terms, fixed), revised))
    route = apply_native_shared_topup(recalc) if recalc else False
    for order, terms, fixed, revised in grouped:
        if route and revised and (order.picking_type_id.id != route or order.dest_address_id):
            raise ValidationError(_("Der Lagerweg passt nicht zur Mindestbestandsauffüllung."))
        values = [dict(vals, product_qty=req.quantity_to_order) for req, vals in revised if req.quantity_to_order]
        created = fixed | _create_draft_shares(Line, terms, values)
        if len(created) > 1:
            order._sab_consolidate_material_lines(only_line_ids=created.ids)
    for order in Line.env["purchase.order"].browse(sorted({order.id for order, *_ in drafts})):
        order.invalidate_recordset(["order_line"])
        order._sab_check_bound_purchase_sources()


class BuyerMatrix(models.Model):
    _inherit = "sab.project.bom"

    def action_sab_open_buyer_matrix(self):
        self.ensure_one()
        self.check_access("read")
        buyer = (self.env.is_superuser() or self.env.user.has_group("base.group_system")
                 or self.env.user.has_group("sab_project.group_sab_purchasing"))
        if not buyer or not self.sab_cabinet_first:
            return self.with_context(sab_open_procurement_matrix=True).action_open_procurement_workspace()
        self._sab_buyer_scope()
        # Retain the dashboard's acknowledgement and material grouping on entry.
        self.action_open_procurement_workspace()
        return {"type": "ir.actions.client", "tag": "sab_project.buyer_matrix",
                "name": _("Einkauf · Materialmatrix"), "params": {"bom_ids": self.ids}, "target": "current"}

    def _sab_buyer_scope(self, lock=False):
        self.ensure_one()
        _purchaser(self.env)
        self.check_access("read")
        order = self._sab_purchase_workflow_order()
        if (self.bom_scope != "procurement" or not self.sab_cabinet_first
                or order.company_id != self.env.company or self.purchase_release_state != "released"
                or self.state != "released"):
            raise ValidationError(_("Bitte eine freigegebene Gesamtstückliste der aktiven Firma auswählen."))
        if lock:
            self._sab_lock_material_edit()
            self.invalidate_recordset(["line_ids", "purchase_release_state", "sab_prepick_state"])
            self._sab_require_prepick_closed()
        cabinets = self.source_cabinet_bom_ids
        cabinets.check_access("read")
        if (not cabinets or self.purchase_release_state != "released"
                or any(c.bom_scope != "cabinet" or c.state != "released" or c.order_id.id != order.id
                       or c.project_id != self.project_id or c.sab_handover_package_id != self for c in cabinets)):
            raise ValidationError(_("Die freigegebenen Verteiler stimmen nicht mit der Gesamtstückliste überein."))
        if lock:
            lines = self.line_ids | self.line_ids.source_cabinet_line_id
            if lines:
                self.env.cr.execute("SELECT id FROM sab_project_bom_line WHERE id IN %s ORDER BY id FOR UPDATE",
                                    [tuple(lines.ids)])
                lines.invalidate_recordset()
        self.line_ids.check_access("read")
        return cabinets.sorted(lambda c: (c.cabinet_line_id.sequence, c.id))

    def _sab_buyer_snapshot(self, lock=False):
        cabinets = self._sab_buyer_scope(lock)
        rows = self._sab_material_rows()
        if any(row["cabinet_id"] not in cabinets.ids for row in rows if not row.get("removed")):
            raise ValidationError(_("Material ohne eindeutigen Verteiler. Bitte unter Details prüfen."))
        sources = self.line_ids.source_cabinet_line_id
        sources.check_access("read")
        # A newly prepared or edited draft also invalidates a previously opened grid.
        links = self.purchase_requirement_ids.sudo().odoo_purchase_line_id.sorted("id")
        purchases = [(line.id, line.order_id.id, line.order_id.state, line.order_id.sab_order_dispatch_state,
                      line.order_id.sab_purchase_membership_revision, line.sab_purchase_line_revision,
                      line.write_date, line.product_qty, line.price_unit, line.discount) for line in links]
        version = fingerprint([dict(id=self.id, user=self.env.uid, company=self.env.company.id,
                                    revision=self.sab_material_revision, cabinets=cabinets.ids, purchases=purchases,
                                    rows=rows, sources=[s._sab_material_row() for s in sources.sorted("id")])])
        return cabinets, rows, version

    def _sab_buyer_locked_lines(self, cabinets, *, lock=False):
        # A cabinet lock prevents additions. A procurement or offer lock
        # protects only the existing allocation, even on a one-line cabinet.
        held = {cid: _("Fertigung bereits in Bearbeitung. Bitte die Änderung mit der Technik abstimmen.")
                for cid in cabinets._sab_production_blocked_bom_ids(lock=lock)}
        if self.sab_prepick_state in ("open", "review"):
            held.update(dict.fromkeys(cabinets.ids, _("Bitte zuerst die Vorkommissionierung abschließen.")))
        blocked = {}
        lines = self.line_ids.filtered(lambda line: not line.sab_material_removed)
        reqs = self.env["sab.purchase.requirement"].sudo().search([("bom_line_id", "in", lines.ids)])
        moved = self.env["stock.move"].sudo().search([
            ("sab_purchase_requirement_id", "in", reqs.ids), ("state", "!=", "cancel")
        ]).sab_purchase_requirement_id
        orders = reqs.odoo_purchase_line_id.order_id
        drafts = orders.filtered(lambda order: _draft_open(order, self.env.company))
        locked = {}
        for req in reqs:
            order_line = req.odoo_purchase_line_id
            if req.sab_commission_batch_id:
                reason = _("Bitte die laufende Kommissionierliste abschließen oder verwerfen.")
            elif (req.stock_movement_id
                  or any(m.movement_type not in ("reserve", "release") for m in req.stock_movement_ids)):
                reason = _("Material wurde bereits gebucht oder entnommen.")
            elif req.purchase_order_line_id or (order_line and order_line.order_id not in drafts):
                reason = _("Bestellung bereits ausgelöst oder mit Folgebelegen verknüpft.")
            elif req in moved:
                reason = _("Für diese Position bestehen bereits Lagerbewegungen.")
            elif req.state not in ("open", "cancel") or (order_line and req.state != "open"):
                reason = _("Der Materialbedarf ist nicht mehr offen.")
            elif order_line and not _draft_editable(order_line):
                reason = _("Sonderkonditionen oder Lieferbestätigung im Bestellentwurf prüfen.")
            else:
                continue
            locked[req.bom_line_id.id] = reason
        for line in lines._sab_approved_quantity_materials():
            locked[line.id] = _("Diese Massenmehrung wurde bereits vom Kunden beauftragt.")
        for line in lines:
            cid = line.source_cabinet_bom_id.id
            reason = held.get(cid) or locked.get(line.id)
            if not reason and not line.source_cabinet_line_id:
                reason = _("Die Zuordnung zur Einzelstückliste fehlt.")
            if not reason and not _editable_ntg(line):
                reason = _("Bitte den bereits bearbeiteten Nachtrag mit dem Vertrieb abstimmen.")
            if reason:
                blocked[cid, material_key(line._sab_material_row())] = reason
        return held, blocked

    def _sab_buyer_draft_plan(self, lines, lock):
        """Check each reciprocal link before touching an existing order."""
        reqs = self.env["sab.purchase.requirement"].sudo().search([
            ("bom_line_id", "in", lines.ids)]).with_env(self.env)
        reqs.check_access("write")
        if lock:
            _lock_requirement_identities(reqs)
        linked = reqs.filtered("odoo_purchase_line_id")
        drafts = linked.odoo_purchase_line_id
        self._sab_check_changeable_material(lines - linked.bom_line_id)
        if not drafts:
            return drafts, []
        orders = drafts.order_id
        orders.check_access("write")
        drafts.check_access("unlink")
        orders._sab_check_purchase_action_user()
        if lock:
            orders._sab_lock_membership_heads()
            orders.invalidate_recordset()
            orders.order_line._sab_lock_membership_change()
            orders.order_line.invalidate_recordset()
        if any(not _draft_open(order.sudo(), self.env.company) for order in orders):
            raise ValidationError(_("Nur unversendete Bestellentwürfe ohne Folgebelege sind änderbar."))
        drafts._sab_check_current_material_identity()
        related = drafts._sab_material_requirements()
        related.check_access("write")
        if lock:
            _lock_requirement_identities(related)
        if (linked - related or any(r.bom_line_id.bom_id != r.bom_id or r.state != "open"
                or r.purchase_order_line_id or r.sab_commission_batch_id or r.stock_movement_id
                or r.bom_line_id.sab_material_removed or r.quantity != r.bom_line_id.quantity
                or r.unit_purchase_price != r.bom_line_id.unit_purchase_price
                or r.supplier_product_id != r.bom_line_id.supplier_product_id
                or any(m.movement_type not in ("reserve", "release") for m in r.sudo().stock_movement_ids)
                for r in related)):
            raise ValidationError(_("Die Bestellzuordnungen sind nicht mehr offen oder nicht eindeutig."))
        orders._sab_check_bound_purchase_sources()
        plan = []
        for line in drafts.sorted("id"):
            if not _draft_editable(line):
                raise ValidationError(_("Diese Bestellposition hat zusätzliche Buchungs- oder Lieferbedingungen."))
            shares = []
            for part in line._sab_allocation_rows().sorted("id"):
                req = part.requirement_id.with_env(self.env)
                shares.append((req, part.stock_article_id.id, part.quantity, req.quantity, req.unit_purchase_price))
            plan.append((line.order_id, _draft_terms(line), shares))
        return drafts, plan

    def _sab_buyer_articles(self, domain, limit=None):
        """Only offer articles eligible for the native project-demand wizard."""
        company = self.env.company
        today = fields.Date.today()
        articles = self.env["sab.supplier.product"].search([
            ("active", "=", True), ("supplier_id.active", "=", True),
            "|", ("valid_from", "=", False), ("valid_from", "<=", today),
            "|", ("valid_until", "=", False), ("valid_until", ">=", today),
            ("unit", "in", ["pcs", "m", "kg"]),
            ("supplier_id.partner_id.active", "=", True),
            ("supplier_id.partner_id.company_id", "in", [False, company.id]),
            ("odoo_product_id.active", "=", True), ("odoo_product_id.purchase_ok", "=", True),
            ("odoo_product_id.company_id", "in", [False, company.id]),
            ("odoo_product_id.is_storable", "=", True),
            ("odoo_product_id.sab_is_montage_time", "=", False),
            *domain,
        ], order="supplier_article_number, id", limit=limit)
        articles.odoo_product_id.check_access("read")
        for article in articles:
            product = article.odoo_product_id
            try:
                number = _check_extra_article(self.env, company, article, product)
            except ValidationError:
                continue
            unit = _ledger_unit(self.env, product.uom_id)
            price = article.net_purchase_price
            if article.unit != unit or not isfinite(price) or not 0 <= price < 10**12:
                continue
            yield dict(article_id=article.id, key=material_key(dict(odoo_product_id=product.id, unit=unit)),
                       number=number, name=product.with_context(display_default_code=False).display_name,
                       unit=unit, supplier=article.supplier_id.name, price=price)

    def action_sab_buyer_search(self, query):
        self._sab_buyer_scope()
        self._sab_require_prepick_closed()
        if not isinstance(query, str) or not query.strip():
            return []
        term = query.strip()[:120]
        return list(self._sab_buyer_articles([
            "|", "|", "|", "|", "|", ("supplier_article_number", "ilike", term),
            ("datanorm_number", "ilike", term),
            ("odoo_product_id.default_code", "ilike", term), ("odoo_product_id.name", "ilike", term),
            ("odoo_product_id.sab_manufacturer_article_number", "ilike", term),
            ("odoo_product_id.sab_datanorm_number", "ilike", term),
        ], limit=100))[:40]

    def action_sab_buyer_grid(self):
        cabinets, current, version = self._sab_buyer_snapshot()
        held, blocked = self._sab_buyer_locked_lines(cabinets)
        raw = {c.id: c.cabinet_line_id.description or c.name for c in cabinets}
        counts = Counter(raw.values())
        labels = [(cid, label if counts[label] == 1 else "%s (#%s)" % (label, cid))
                  for cid, label in raw.items()]
        known, baseline = self._sab_material_baseline_rows()
        baseline = baseline if known else None
        index = {line.id: line for line in self.line_ids}
        cells = defaultdict(lambda: defaultdict(list))
        suppliers = defaultdict(set)
        for row in current:
            if row["removed"]:
                continue
            key, cid = material_key(row), row["cabinet_id"]
            reason = blocked.get((cid, key), "")
            line = index[row["id"]]
            if line.supplier_product_id:
                suppliers[key].add(line.supplier_product_id.supplier_id.name or "")
            cells[key][str(cid)].append(dict(id=line.id, qty=line.quantity, price=line.unit_purchase_price,
                editable=not reason, lockedReason=reason,
                label=" · ".join(filter(None, (row.get("lv"), row.get("bmk"))))))
        # A product with multiple valid suppliers requires explicit selection.
        candidates = defaultdict(list)
        product_ids = {row["odoo_product_id"] for row in current if not row["removed"] and row["odoo_product_id"]}
        for article in self._sab_buyer_articles([("odoo_product_id", "in", sorted(product_ids))]):
            candidates[article["key"]].append(article)
        rows = []
        for bucket in matrix_data(labels, current, baseline):
            if not bucket["current_ids"]:
                continue
            line = index[bucket["current_ids"][0]]
            product = line.odoo_product_id or line.product_id.odoo_product_id or line.product_id
            key = bucket["key"]
            cost, quote = bucket["costs"][:2]
            quoted_qty = bucket["stage_quantities"][1]
            article = candidates[key][0] if len(candidates[key]) == 1 else {}
            rows.append(dict(key=key, name=product.with_context(display_default_code=False).display_name,
                number=_number(product), unit=bucket["unit"], optional=bucket["optional"], can_add=bool(article),
                article_id=article.get("article_id", False), article_price=article.get("price"),
                offer_unit=float(quote / quoted_qty) if quote is not None and quoted_qty else None,
                supplier=", ".join(sorted(suppliers[key])), cells=dict(cells[key]),
                offer=float(quote) if quote is not None else None, current=float(cost) if cost is not None else None))
        order = self._sab_purchase_workflow_order()
        pending_extras = self.purchase_requirement_ids.filtered(
            lambda r: r.state == "open" and not r.optional and not r.bom_line_id.sab_material_removed
            and r.bom_line_id.sab_extra_material_usage in ("internal", "ntg")
            and not r.odoo_purchase_line_id and not r.purchase_order_line_id
            and (r.quantity_to_order > 0 if r.quantity_to_order_manual else r.shortage_quantity > 1e-9))
        return dict(version=version, order_name=self.procurement_reference or self.name,
                    currency=order.company_id.currency_id.name, rows=rows,
                    columns=[dict(id=cid, name=name, editable=False, correctable=cid not in held,
                                  can_add=cid not in held, correctionBlockedReason=held.get(cid, ""))
                             for cid, name in labels],
                    offer=_total(baseline), current=_total(current),
                    prepick=self.sab_prepick_state, has_orders=self.sab_has_orders, covered=self.sab_buy_done,
                    pending_extras=len(pending_extras))

    def _sab_buyer_plan(self, version, cabinet_id, changes, lock=False):
        cabinets, rows, current = self._sab_buyer_snapshot(lock)
        if version != current or type(cabinet_id) is not int or cabinet_id not in cabinets.ids:
            raise ValidationError(_("Die Stückliste wurde geändert. Bitte die Matrix neu öffnen."))
        cabinet = self.browse(cabinet_id)
        self._sab_require_prepick_closed()
        if not isinstance(changes, list) or not changes:
            raise ValidationError(_("Bitte Änderungen eines Verteilers auswählen."))
        before = [r for r in rows if r["cabinet_id"] == cabinet_id]
        proposed = {r["id"]: dict(r) for r in before}
        quantities = []
        article_ids = set()
        edit_fields = {"key", "bom_id", "line_id", "qty", "price"}
        for edit in changes:
            if not isinstance(edit, dict) or type(edit.get("line_id")) is not int:
                raise ValidationError(_("Ungültige Materialposition."))
            if edit["line_id"] == 0:
                if (set(edit) != edit_fields | {"article_id", "usage"} or type(edit["article_id"]) is not int
                        or not 0 < edit["article_id"] < 2**31
                        or edit["usage"] not in ("project_internal", "project_ntg")):
                    raise ValidationError(_("Bitte Lieferantenartikel und Materialverwendung auswählen."))
                article_ids.add(edit["article_id"])
            elif set(edit) != edit_fields:
                raise ValidationError(_("Bestehende Zuordnungen dürfen nicht umgebunden werden."))
            quantities.append({k: edit[k] for k in ("key", "bom_id", "line_id", "qty")})
        try:
            validate_edits(quantities, {cabinet_id}, {cabinet_id: before})
        except ValueError as exc:
            raise ValidationError(str(exc)) from exc

        articles = {}
        if article_ids:
            self.check_access("write")
            cabinet.check_access("write")
            self._sab_check_material_production(cabinet)
            extra = self.env["sab.native.stock.extra"]
            extra.check_access("create")
            articles = {a["article_id"]: a for a in self._sab_buyer_articles([("id", "in", sorted(article_ids))])}
        groups, additions = defaultdict(dict), []
        numbers = {}
        for edit in changes:
            lid, price, qty = edit["line_id"], edit["price"], edit["qty"]
            if not lid:
                article = articles.get(edit["article_id"])
                if not article or article["key"] != edit["key"]:
                    raise ValidationError(_("Lieferantenartikel oder Einheit nicht mehr gültig. Bitte neu auswählen."))
                label = _("Interne Mehrkosten") if edit["usage"] == "project_internal" else _("Nachtrag")
                row = dict(id=0, cabinet_id=cabinet_id, odoo_product_id=self.env["sab.supplier.product"].browse(
                    article["article_id"]).odoo_product_id.id, product=article["name"], unit=article["unit"],
                    quantity=qty, unit_purchase_price=price, supplier_product_id=article["article_id"],
                    optional=False, removed=False)
                numbers[edit["key"]] = article["number"]
                additions.append((row, edit["usage"], "%s · %s" % (label, article["supplier"])))
            else:
                row = proposed[lid]
            if (type(price) not in (int, float) or not 0 <= price < 10**12 or not isfinite(price)
                    or round(price, 4) != price or (row["unit"] == "pcs" and qty != int(qty))):
                raise ValidationError(_("Stück nur ganzzahlig, EK mit maximal vier Nachkommastellen eingeben."))
            if not lid:
                continue
            if not qty:
                price = row["unit_purchase_price"]
            if qty == row["quantity"] and price == row["unit_purchase_price"]:
                continue
            row.update(quantity=qty, unit_purchase_price=price, removed=not qty)
            groups[edit["key"]][lid] = (qty, price)
        if not additions and (not groups or not any(not row["removed"] for row in proposed.values())):
            raise ValidationError(_("Bitte Material ändern. Mindestens eine Position muss im Verteiler verbleiben."))
        held, blocked = self._sab_buyer_locked_lines(cabinets, lock=lock)
        affected = self.env["sab.project.bom.line"]
        for key in groups:
            lines = self._sab_matrix_group_for_key(key).line_ids.filtered(lambda l: l.source_cabinet_bom_id == cabinet)
            reason = held.get(cabinet.id) or blocked.get((cabinet.id, key))
            if reason:
                raise ValidationError(reason)
            if not set(groups[key]).issubset(lines.ids):
                raise ValidationError(_("Die Materialzuordnung wurde geändert. Bitte die Matrix neu öffnen."))
            affected |= lines
        draft_lines, drafts = self._sab_buyer_draft_plan(affected, lock)
        extra_rows = [row for row, _, _label in additions]
        after = list(proposed.values()) + extra_rows
        # The offer snapshot uses cabinet line IDs, the buyer edits package
        # lines. Map the exact allocation, never just the article or its name.
        package_ids = {row["source_id"]: row["id"] for row in before if row["source_id"]}
        offered = [dict(row, id=package_ids[row["id"]]) for row in cabinet.sab_material_baseline or []
                   if row["id"] in package_ids] if cabinet.sab_material_baseline_known else []
        linked_ids = {line.id for line in affected if line.source_cabinet_line_id._sab_quantity_eligible()}
        review = cabinet_review(cabinet.id, cabinet.cabinet_line_id.description or cabinet.name, before, after,
                                numbers, linked_ids=linked_ids, offered=offered)
        # New rows already have their own usage selector. Pending NTG changes
        # update the unpriced supplement directly, never a second offer line.
        preclassified = {"0"} | {str(line.id) for line in affected
                                 if line.sab_extra_material_usage in ("internal", "ntg")}
        for difference in review["changes"]:
            if difference.get("decision_key") in preclassified:
                for field in ("decision_key", "decision_kind", "extra_qty"):
                    difference.pop(field)
        # Each addition occupies a previously empty key, appended in input order.
        for difference, (_row, _usage, label) in zip(reversed(review["changes"]), reversed(additions)):
            difference["label"] = label
        reviewed = [proposed.get(r["id"], r) for r in rows] + extra_rows
        known, baseline = self._sab_material_baseline_rows()
        technical_known, technical = self._sab_material_technical_rows()
        data = dict(cabinet=review, previous=_total(rows), current=_total(reviewed),
                    offer=_total(baseline) if known else None, technical=_total(technical) if technical_known else None)
        # Include draft changes in the cost confirmation even when this save
        # only adds new articles and therefore edits no existing order line.
        targets = extra_drafts(self, self.env["sab.supplier.product"].browse(sorted(article_ids)), lock=lock)
        orders = draft_lines.order_id | self.env["purchase.order"].browse([o.id for o in targets.values()])
        data["draft_orders"] = orders.sorted("id").mapped("name")
        # A buyer may retire uncalculated material, but never cancel a sales
        # draft. Warn before the last active source is retired. A replacement
        # added in this save joins the same open review before removals.
        removed = affected.sudo().filtered(lambda line: proposed[line.id]["removed"])
        data["empty_ntg_review"] = not any(usage == "project_ntg" for _, usage, _ in additions) and any(
            not any(not row.sab_material_removed for row in revision.sab_purchase_ntg_source_ids - removed)
            for revision in removed.sab_purchase_ntg_revision_id)
        purchase = [(order.id, order.write_date, terms,
                     [(r.id, stock_id, qty, old_qty, old_price, r.quantity_to_order, r.quantity_to_order_manual,
                       r.include_minimum_stock_replenishment) for r, stock_id, qty, old_qty, old_price in shares])
                    for order, terms, shares in drafts]
        data["token"] = fingerprint([dict(id=cabinet_id, version=current, changes=changes, preview=data,
                                          drafts=purchase, articles=list(articles.values()),
                                          targets=sorted((sid, o.id, o.write_date) for sid, o in targets.items()))])
        return data, groups, additions, draft_lines, drafts, targets

    def action_sab_buyer_review(self, version, cabinet_id, changes):
        return self._sab_buyer_plan(version, cabinet_id, changes)[0]

    def action_sab_buyer_apply(self, version, cabinet_id, changes, token, reason, confirmed, decisions=None):
        if confirmed is not True or not isinstance(reason, str) or not reason.strip() or len(reason) > 500:
            raise ValidationError(_("Bitte Änderungsgrund eintragen und die Änderungen bestätigen."))
        with self.env.cr.savepoint():
            review, groups, additions, draft_lines, drafts, targets = self._sab_buyer_plan(
                version, cabinet_id, changes, lock=True)
            if review["token"] != token:
                raise ValidationError(_("Die Mengen oder Kosten haben sich geändert. Bitte erneut prüfen."))
            try:
                choices = technical_decisions([review["cabinet"]], decisions)
            except ValueError as exc:
                raise ValidationError(str(exc)) from exc
            # Add first so a replacement may remove the last former material.
            Extra = self.env["sab.native.stock.extra"].with_context({}, lang=self.env.lang,
                allowed_company_ids=[self.env.company.id])
            added = self.env["sab.purchase.requirement"]
            for row, usage, _label in sorted(additions, key=lambda entry: entry[0]["odoo_product_id"]):
                extra = Extra.create(dict(source_package_id=self.id, package_id=self.id, cabinet_id=cabinet_id,
                                  article_id=row["supplier_product_id"], package_usage=usage,
                                  quantity=row["quantity"], price_unit=row["unit_purchase_price"],
                                  reason=reason.strip()))
                extra.action_add()
                added |= extra.result_requirement_id
            # Normal ORM unlink clears all inverse demand links and invalidates
            # old approval scopes. A failed edit or rebuild rolls back everything.
            if draft_lines:
                draft_lines.unlink()
            Editor = self.env["sab.bom.material.edit"].with_context({}, lang=self.env.lang,
                allowed_company_ids=[self.env.company.id])
            for key, edits in groups.items():
                # Resolve each group after the previous editor has rebuilt demand.
                group = self._sab_matrix_group_for_key(key)
                notes = [reason.strip()]
                for line in group.line_ids.filtered(lambda l: l.id in edits):
                    delta = round(edits[line.id][0] - line.quantity, 3)
                    if delta < 0 and line.source_cabinet_line_id.sab_source_calculation_line_id:
                        self._sab_add_offer_quantity(line, delta)
                    choice = choices.get((cabinet_id, line.id))
                    if choice:
                        usage, qty, _kind = choice
                        label = (_("Massenmehrung zum bisherigen Preis ohne NTG-Aufschlag")
                                 if usage == "project_quantity" else _("Intern · nicht weiterberechnen"))
                        notes.append(_("Position %(line)s · +%(qty)s · %(label)s",
                                       line=line.id, qty=qty, label=label))
                wizard = Editor.create(dict(group_id=group.id, scope_cabinet_id=cabinet_id, reason="\n".join(notes)))
                selected = {line.package_line_id.id: line.id for line in wizard.line_ids}
                commands = [Command.update(selected[lid], dict(quantity=qty, unit_purchase_price=price)
                            if qty else dict(remove=True)) for lid, (qty, price) in edits.items()]
                wizard.write({"line_ids": commands, "confirm_allocation": True})
                allowed = {}
                for line in group.line_ids.filtered(lambda l: l.id in edits and l.sab_extra_material_usage == "ntg"):
                    if not _editable_ntg(line):
                        raise ValidationError(_("Dieser Nachtrag wurde bereits bearbeitet. Bitte die Matrix neu öffnen."))
                    qty, price = edits[line.id]
                    allowed[line.id] = allowed[line.source_cabinet_line_id.id] = (qty, price, not qty)
                scope = _REVIEWED_NTG.set((self.env.cr, self.env.uid, allowed))
                try:
                    wizard.action_apply()
                finally:
                    _REVIEWED_NTG.reset(scope)
            _restore_drafts(drafts, {lid for edits in groups.values() for lid in edits}, self.env)
            pending = added.filtered(lambda r: r.shortage_quantity > 1e-9 and
                                     r.supplier_product_id.supplier_id.id in targets)
            append_extra_shortages(pending, {r.id: targets[r.supplier_product_id.supplier_id.id] for r in pending})
            for (_cid, lid), (usage, qty, _kind) in choices.items():
                if usage == "project_quantity":
                    self._sab_add_offer_quantity(self.env["sab.project.bom.line"].browse(lid), qty)
            grid = self.action_sab_buyer_grid()
            grid["applied_drafts"] = sorted({order.name for order, *_ in drafts}
                                            | set(pending.odoo_purchase_order_id.mapped("name")))
            return grid
