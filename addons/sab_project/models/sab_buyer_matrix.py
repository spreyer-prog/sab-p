"""One grid per handed-over request, using the existing allocation and extra material workflows."""
from collections import Counter, defaultdict
from math import isfinite

from odoo import Command, _, fields, models
from odoo.exceptions import ValidationError

from .sab_bom_material_control import _purchaser
from .sab_material_logic import fingerprint, material_key
from .sab_material_matrix import matrix_data
from .sab_material_matrix_costs import _amount
from .sab_native_stock_extra import _check_extra_article, _ledger_unit
from .sab_technical_matrix import _number
from .sab_technical_matrix_diff import cabinet_review, validate_edits


def _total(rows):
    value = _amount(rows, False)
    return float(value) if value is not None else None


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
        version = fingerprint([dict(id=self.id, user=self.env.uid, company=self.env.company.id,
                                    revision=self.sab_material_revision, cabinets=cabinets.ids,
                                    rows=rows, sources=[s._sab_material_row() for s in sources.sorted("id")])])
        return cabinets, rows, version

    def _sab_buyer_locked_lines(self, cabinets):
        # Existence flags only. Downstream records need not be readable by buyers.
        held = set(self.env["sab.production.order"].sudo().search([
            ("bom_id", "in", cabinets.ids)]).bom_id.ids)
        if self.sab_prepick_state in ("open", "review"):
            held.update(cabinets.ids)
        blocked = set()
        lines = self.line_ids.filtered(lambda line: not line.sab_material_removed)
        reqs = self.env["sab.purchase.requirement"].sudo().search([("bom_line_id", "in", lines.ids)])
        moved = self.env["stock.move"].sudo().search([
            ("sab_purchase_requirement_id", "in", reqs.ids), ("state", "!=", "cancel")
        ]).sab_purchase_requirement_id
        protected = (moved | reqs.filtered(lambda r: r.state not in ("open", "cancel")
                     or r.purchase_order_line_id or r.odoo_purchase_line_id or r.sab_commission_batch_id
                     or any(m.movement_type not in ("reserve", "release") for m in r.stock_movement_ids)))
        locked = set(protected.bom_line_id.ids)
        for line in lines:
            if (line.id in locked or line.source_cabinet_bom_id.id in held or not line.source_cabinet_line_id
                    or line.sab_extra_material_usage == "ntg" or line.sab_purchase_ntg_revision_id):
                blocked.add((line.source_cabinet_bom_id.id, material_key(line._sab_material_row())))
        return held, blocked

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
        editable = set()
        for row in current:
            if row["removed"]:
                continue
            key, cid = material_key(row), row["cabinet_id"]
            writable = (cid, key) not in blocked
            if writable:
                editable.add(cid)
            line = index[row["id"]]
            if line.supplier_product_id:
                suppliers[key].add(line.supplier_product_id.supplier_id.name or "")
            cells[key][str(cid)].append(dict(id=line.id, qty=line.quantity, price=line.unit_purchase_price,
                editable=writable, label=" · ".join(filter(None, (row.get("lv"), row.get("bmk"))))))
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
        return dict(version=version, order_name=self.procurement_reference or self.name,
                    currency=order.company_id.currency_id.name, rows=rows,
                    columns=[dict(id=cid, name=name, editable=False, correctable=cid in editable,
                                  can_add=cid not in held) for cid, name in labels],
                    offer=_total(baseline), current=_total(current),
                    prepick=self.sab_prepick_state, has_orders=self.sab_has_orders, covered=self.sab_buy_done)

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
        for key in groups:
            lines = self._sab_matrix_group_for_key(key).line_ids.filtered(lambda l: l.source_cabinet_bom_id == cabinet)
            if (not set(groups[key]).issubset(lines.ids) or any(
                    not l.source_cabinet_line_id or l.sab_purchase_ntg_revision_id
                    or l.sab_extra_material_usage == "ntg" for l in lines)):
                raise ValidationError(_("Diese Materialzuordnung ist geschützt."))
            self._sab_check_changeable_material(lines)
        extra_rows = [row for row, _, _label in additions]
        after = list(proposed.values()) + extra_rows
        review = cabinet_review(cabinet.id, cabinet.cabinet_line_id.description or cabinet.name, before, after, numbers)
        # Each addition occupies a previously empty key, appended in input order.
        for difference, (_row, _usage, label) in zip(reversed(review["changes"]), reversed(additions)):
            difference["label"] = label
        reviewed = [proposed.get(r["id"], r) for r in rows] + extra_rows
        known, baseline = self._sab_material_baseline_rows()
        technical_known, technical = self._sab_material_technical_rows()
        data = dict(cabinet=review, previous=_total(rows), current=_total(reviewed),
                    offer=_total(baseline) if known else None, technical=_total(technical) if technical_known else None)
        data["token"] = fingerprint([dict(id=cabinet_id, version=current, changes=changes, preview=data,
                                          articles=list(articles.values()))])
        return data, groups, additions

    def action_sab_buyer_review(self, version, cabinet_id, changes):
        return self._sab_buyer_plan(version, cabinet_id, changes)[0]

    def action_sab_buyer_apply(self, version, cabinet_id, changes, token, reason, confirmed):
        if confirmed is not True or not isinstance(reason, str) or not reason.strip() or len(reason) > 500:
            raise ValidationError(_("Bitte Änderungsgrund eintragen und die Änderungen bestätigen."))
        with self.env.cr.savepoint():
            review, groups, additions = self._sab_buyer_plan(version, cabinet_id, changes, lock=True)
            if review["token"] != token:
                raise ValidationError(_("Die Mengen oder Kosten haben sich geändert. Bitte erneut prüfen."))
            # Add first so a replacement may remove the last former material.
            Extra = self.env["sab.native.stock.extra"].with_context({}, lang=self.env.lang,
                allowed_company_ids=[self.env.company.id])
            for row, usage, _label in sorted(additions, key=lambda entry: entry[0]["odoo_product_id"]):
                Extra.create(dict(source_package_id=self.id, package_id=self.id, cabinet_id=cabinet_id,
                                  article_id=row["supplier_product_id"], package_usage=usage,
                                  quantity=row["quantity"], price_unit=row["unit_purchase_price"],
                                  reason=reason.strip())).action_add()
            Editor = self.env["sab.bom.material.edit"].with_context({}, lang=self.env.lang,
                allowed_company_ids=[self.env.company.id])
            for key, edits in groups.items():
                # Resolve each group after the previous editor has rebuilt demand.
                group = self._sab_matrix_group_for_key(key)
                wizard = Editor.create(dict(group_id=group.id, scope_cabinet_id=cabinet_id, reason=reason.strip()))
                selected = {line.package_line_id.id: line.id for line in wizard.line_ids}
                commands = [Command.update(selected[lid], dict(quantity=qty, unit_purchase_price=price)
                            if qty else dict(remove=True)) for lid, (qty, price) in edits.items()]
                wizard.write({"line_ids": commands, "confirm_allocation": True})
                wizard.action_apply()
            return self.action_sab_buyer_grid()
