"""Dynamic cabinet matrix, calculated exclusively from existing material rows."""
from collections import Counter
from decimal import Decimal
from markupsafe import Markup

from .sab_material_logic import material_key, number, row_cost
from .sab_material_matrix_procurement import procurement_cells, supplier_cell_action
from .sab_material_matrix_columns import matrix_signal_cell, reference_unit_cost, render_percent_delta
from .sab_material_matrix_bmk import matrix_bmk


def matrix_data(columns, current, offer=None, technical=None):
    """Use cabinet IDs (not labels) and the existing product/unit/optional key.

    None means an incomplete reference snapshot; [] means a known empty one.
    Removed rows never count towards quantities or costs. A reference-only
    article remains visible with zero current quantity. Zero EK on a positive
    quantity is not assumed to be a verified price.
    """
    ids = [cid for cid, _ in columns]
    if not all(ids) or len(set(ids)) != len(ids):
        raise ValueError("Verteilerzuordnung ist nicht eindeutig.")
    buckets = {}
    unknown = [False, offer is None, technical is None]
    for stage, rows in enumerate((current, offer or [], technical or [])):
        for row in rows:
            if row.get("removed"):
                continue
            key = material_key(row)
            qty = Decimal(str(number(row.get("quantity"))))
            cost = row_cost(row)
            bucket = buckets.setdefault(key, {
                "key": key, "product": row.get("product") or key,
                "unit": row.get("unit", "pcs"), "optional": bool(row.get("optional")),
                "quantities": dict.fromkeys(ids, Decimal(0)), "unassigned": Decimal(0),
                "costs": [Decimal(0), Decimal(0), Decimal(0)],
                "stage_quantities": [Decimal(0), Decimal(0), Decimal(0)],
                "missing": [False, False, False], "lv": set(), "notes": set(), "current_ids": [], "bmk_values": [],
            })
            bucket["costs"][stage] += cost
            bucket["stage_quantities"][stage] += qty
            if qty > 0 and not number(row.get("unit_purchase_price")):
                bucket["missing"][stage] = True
            if stage == 0:
                bucket["current_ids"].append(row.get("id"))
                bucket["bmk_values"].append(row.get("bmk"))
                cid = row.get("cabinet_id")
                if cid in bucket["quantities"]:
                    bucket["quantities"][cid] += qty
                else:
                    bucket["unassigned"] += qty
                if row.get("lv"):
                    bucket["lv"].add(row["lv"])
                if row.get("note"):
                    bucket["notes"].add(row["note"])
    for bucket in buckets.values():
        bucket["quantity"] = sum(bucket["quantities"].values(), bucket["unassigned"])
        bucket["stage_quantities"] = [None if unknown[i] else value
                                      for i, value in enumerate(bucket["stage_quantities"])]
        bucket["costs"] = [None if unknown[i] or bucket["missing"][i] else cost
                           for i, cost in enumerate(bucket["costs"])]
    return list(buckets.values())


def _technical_quantity_cell(link, cabinet_id, row, qty):
    value = link("technical", cabinet_id, row["key"], qty(row["quantities"][cabinet_id]))
    if row["key"].startswith("odoo:"):
        value = Markup('%s<br/><small title="Alle aktiven Zuordnungen dieses Artikels in diesem Verteiler bearbeiten; Menge gilt je Zuordnung">%s · %s · %s</small>') % (
            value, link("technical-quantity", cabinet_id, row["key"], "Menge je Zuordnung"),
            link("technical-replace", cabinet_id, row["key"], "Tauschen"),
            link("technical-remove", cabinet_id, row["key"], "Entfernen"))
    return value


def render_matrix(columns, current, offer=None, technical=None, currency="EUR", *, procurement=None,
                  edit_cabinets=(), purchase_edit=False, purchase_keys=(), purchase_scopes=(),
                  scoped_only=False):
    rows = matrix_data(columns, current, offer, technical)
    labels = Counter(name for _, name in columns)
    headers = ["Pos.", "Artikel", "LV / NTG", "Optional", "Einheit",
               "Gesamtmenge", "Angebots-EK", "Aktueller EK", "Δ Angebot",
               "Technik-EK", "Δ Technik", "Bemerkung"]
    if procurement is not None:
        headers += ["Artikelnummer", "Lieferant", "Voraussichtlicher Liefertermin", "Fehlmenge", "Bestellung",
                    "Artikel-Ampel", "Angebotsmenge", "Ø Angebots-EK/Einheit",
                    "Ø aktueller EK/Einheit", "Technikmenge", "Ø Technik-EK/Einheit"]
    headers += ['Δ Angebot (%)', 'Δ Technik (%)', 'BMK']
    headers += [name if labels[name] == 1 else "%s (#%s)" % (name, cid)
                for cid, name in columns]
    has_unassigned = any(row["unassigned"] for row in rows)
    if has_unassigned:
        headers.append("Nicht zugeordnet")

    def qty(value):
        return format(value, "f").rstrip("0").rstrip(".") if "." in format(value, "f") else format(value, "f")

    def money(value, signed=False):
        if value is None:
            return "Nicht erfasst"
        return ("%+.2f" if signed else "%.2f") % value + " " + currency

    def delta(now, old):
        if now is None or old is None:
            return "Nicht erfasst"
        value = now - old
        color = "text-danger" if value > 0 else "text-success" if value < 0 else ""
        return Markup('<span class="%s">%s</span>') % (color, money(value, True))

    def link(kind, cabinet_id, key, value):
        # The link is only an action selector; the server resolves live records
        # and repeats role, scope and state checks before opening an editor.
        return Markup('<a href="#sab-matrix/%s/%s/%s">%s</a>') % (
            kind, cabinet_id, key, value)

    head = Markup("").join(Markup("<th>%s</th>") % h for h in headers)
    body = []
    for index, row in enumerate(rows, 1):
        now, base, tech = row["costs"]
        cells = [index, row["product"], ", ".join(sorted(row["lv"])),
                 "Ja" if row["optional"] else "", row["unit"], qty(row["quantity"]),
                 money(base), money(now), delta(now, base), money(tech), delta(now, tech),
                 "; ".join(sorted(row["notes"]))]
        if procurement is not None:
            cells += procurement_cells(row["current_ids"], procurement, row["optional"])
            signal, color = matrix_signal_cell(row["current_ids"], procurement)
            current_qty, offer_qty, tech_qty = row["stage_quantities"]
            cells += [
                Markup('<span class="%s">%s</span>') % (color, signal) if color else signal,
                qty(offer_qty) if offer_qty is not None else "Nicht erfasst",
                reference_unit_cost(offer_qty, base, currency),
                reference_unit_cost(current_qty, now, currency),
                qty(tech_qty) if tech_qty is not None else "Nicht erfasst",
                reference_unit_cost(tech_qty, tech, currency),
            ]
        cells += [render_percent_delta(now, base), render_percent_delta(now, tech),
                  matrix_bmk(row['bmk_values'])]
        if (row["key"] in purchase_keys or (not scoped_only and purchase_edit)) and row["current_ids"]:
            cells[1] = link("purchase", 0, row["key"], cells[1])
            if procurement is not None:
                supplier_text = supplier_cell_action(cells[13], row["current_ids"], procurement)
                cells[13] = link("supplier", 0, row["key"], supplier_text)
                # Keep the actual order references as the cell value. The
                # icon and tooltip expose the action without mixing a UI label
                # into the purchase-order numbers or the missing-data marker.
                cells[16] = Markup('<a href="#sab-matrix/purchase-details/0/%s" title="Bedarf / Bestellstatus" aria-label="Bedarf / Bestellstatus: %s">%s<span class="fa fa-list ms-1" aria-hidden="true"></span></a>') % (
                    row['key'], cells[16], cells[16])
        editable_scopes = [cid for cid, _ in columns
                           if cid in edit_cabinets and row["quantities"][cid] > 0]
        if not scoped_only and len(editable_scopes) > 1:
            cells[1] = Markup('%s<br/>%s') % (
                cells[1], link("technical-all", 0, row["key"], "Technik: alle bearbeitbaren Zuordnungen"))
            if row["key"].startswith("odoo:"):
                cells[1] = Markup('%s<br/><small title="Nur aktuelle technische Entwürfe; freigegebene Verteiler bleiben unverändert">Alle %s bearbeitbaren Verteiler: %s · %s · %s</small>') % (
                    cells[1], len(editable_scopes),
                    link("technical-quantity-all", 0, row["key"], "Menge je Zuordnung"),
                    link("technical-replace-all", 0, row["key"], "Tauschen"),
                    link("technical-remove-all", 0, row["key"], "Entfernen"))
        cells += [
            _technical_quantity_cell(link, cid, row, qty)
            if cid in edit_cabinets and row["quantities"][cid] > 0
            else link("technical-add", cid, row["key"], qty(row["quantities"][cid]))
            if not scoped_only and cid in edit_cabinets and row["current_ids"] and row["quantities"][cid] == 0
            else (Markup('%s<br/>%s') % (
                    link("purchase-cabinet", cid, row["key"], qty(row["quantities"][cid])),
                    link("supplier-cabinet", cid, row["key"], "Lieferant (Paket)"))
                  if scoped_only else link("purchase-cabinet", cid, row["key"], qty(row["quantities"][cid])))
            if row["quantities"][cid] > 0 and (purchase_edit or (cid, row["key"]) in purchase_scopes)
            else qty(row["quantities"][cid])
            for cid, _ in columns
        ]
        if has_unassigned:
            cells.append(qty(row["unassigned"]))
        body.append(Markup("<tr>%s</tr>") % Markup("").join(
            Markup("<td>%s</td>") % cell for cell in cells))
    return Markup('<div class="table-responsive sab_material_matrix_scroll"><table class="table table-sm table-striped sab_material_matrix_table">'
                  '<thead><tr>%s</tr></thead><tbody>%s</tbody></table></div>') % (
                      head, Markup("").join(body))
