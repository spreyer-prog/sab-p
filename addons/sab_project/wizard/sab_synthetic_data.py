"""Deterministic, fictional inputs for the development-only import action."""
import io
import zipfile


def build_payloads():
    from openpyxl import Workbook

    yield "supplier", "TEST_DATEV.csv", (
        '"EXTF";700;16\r\n'
        'Konto;Name (Adressattyp Unternehmen);Ort;Land\r\n'
        'SABP-SYN-L01;SABP-SYN Testlieferant;Teststadt;DE\r\n'
        'SABP-SYN-L02;SABP-SYN Testlieferant;Testort;DE\r\n'
    ).encode("cp1252")
    yield "customer", "TEST_Kunden.csv", (
        "Name/Firma;Kundennummer;Ort - Standard Rechnungsadresse\r\n"
        "SABP-SYN Prüfgeräte;SABP-SYN-K01;Teststadt\r\n"
        "SABP-SYN Prüfgeräte;SABP-SYN-K02;Testort\r\n"
        "SABP-SYN Anlagen;SABP-SYN-K03;Testdorf\r\n"
    ).encode("cp1252")

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "SABP-SYN"
    for index, factor in enumerate((0.35, 0, None), 1):
        for col, value in {4: 0.25, 5: 0.5, 6: 0.1, 8: 100, 9: 10,
                           10: factor, 11: 3, 12: 0, 18: f"SABP-SYN Klemme {index}",
                           19: 12, 43: 1.25}.items():
            sheet.cell(20 + index, col, value)
    output = io.BytesIO()
    workbook.save(output)
    workbook.close()
    yield "calculation", "TEST_Kalkulation.xlsx", output.getvalue()

    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        for variant in ("Direkt", "KurztextinklTyp"):
            lines = ["V;050;A;20261226;EUR;;;;SABP-SYN Hersteller;Test;;;;;"]
            for index, unit in enumerate(("PCE", "MTR", "KGM"), 1):
                number = f"SABP-SYN-A0{index}"
                label = f"SABP-SYN Testartikel {index}"
                if variant == "KurztextinklTyp":
                    label = f"T{index} {label}"
                fields = ["A", "N", number, label, "", unit, "1", "1",
                          str(125 * index), "V2", "", "", f"T{index}",
                          "", "", "", number, "", "", "", "5", ""]
                lines.append(";".join(fields))
            lines.append("E;")
            archive.writestr(f"TEST_{variant}.001", "\r\n".join(lines).encode("cp1252"))
    yield "datanorm", "TEST_DATANORM.zip", output.getvalue()


def seed_development_database(batch):
    """Use the four real importers. Only the fictional package is allowed here."""
    from odoo.exceptions import UserError

    if not batch._can_load_test_data():
        raise UserError("Diese Datenbank ist für Testdaten gesperrt.")
    env = batch.env
    sample_name = "SABP-SYN Musterprojekt UV 5 und UV 7"
    keys = {
        "customers": ("res.partner", "ref", ["SABP-SYN-K01", "SABP-SYN-K02", "SABP-SYN-K03"]),
        "suppliers": ("sab.supplier", "supplier_number", ["SABP-SYN-L01", "SABP-SYN-L02"]),
        "items": ("sab.calculation.item", "name", [f"SABP-SYN Klemme {i}" for i in range(1, 4)]),
        "products": ("product.product", "sab_manufacturer_article_number",
                     [f"SABP-SYN-A0{i}" for i in range(1, 4)]),
        "prices": ("sab.supplier.product", "supplier_article_number",
                   [f"SABP-SYN-A0{i}" for i in range(1, 4)]),
    }

    def lookup(kind):
        model, field, numbers = keys[kind]
        domain = [(field, "in", numbers)]
        if kind == "customers":
            domain.append(("parent_id", "=", False))
        return env[model].with_context(active_test=False).search(domain)

    if env["project.project"].with_context(active_test=False).search_count([("name", "=", sample_name)]):
        raise UserError("Testprojekt existiert bereits. Keine automatische Änderung.")
    fresh = not any(lookup(kind) for kind in keys)
    if fresh:
        batch.create({}).action_load_test_data()

    # Pre-existing complete manual imports may be used, never re-imported.
    # Abort on partial sets or collisions instead of silently updating a price.
    data = {}
    for kind, (_model, field, expected) in keys.items():
        records = lookup(kind)
        if sorted(records.mapped(field)) != sorted(expected):
            raise UserError("Testdaten fehlen oder sind nicht eindeutig (%s)." % kind)
        data[kind] = {rec[field]: rec for rec in records}
    if any(item.legacy_source_sheet != "SABP-SYN" for item in data["items"].values()):
        raise UserError("Abweichende Herkunft der Testkalkulation.")
    for number, article in data["products"].items():
        price = data["prices"][number]
        if (price.odoo_product_id != article or price.supplier_id != data["suppliers"]["SABP-SYN-L01"]
                or price.purchase_price <= 0):
            raise UserError("DATANORM-Zuordnung oder Testpreis fehlt.")

    if fresh:
        add_synthetic_material(batch, list(data["items"].values()))
    item = data["items"]["SABP-SYN Klemme 1"]
    material = item.product_line_ids.filtered(lambda line: not line.is_auto_montage_time)
    if (len(material) != 1 or material.odoo_product_id != data["products"]["SABP-SYN-A01"]
            or material.quantity != 2 or material.unit != "pcs" or item.legacy_time_minutes != 3):
        if fresh:
            raise UserError("Das Testmaterial fehlt in der Kalkulation.")
        # Never change an earlier, possibly hand-edited, import.
        item = env["sab.calculation.item"].create({
            "name": "SABP-SYN Musterbaugruppe", "quotation_text": "SABP-SYN Klemme 1",
            "legacy_time_minutes": 3, "mechanical_factor": 25, "wiring_factor": 50, "testing_factor": 25,
        })
        env["sab.calculation.item.line"].create({
            "calculation_item_id": item.id, "odoo_product_id": data["products"]["SABP-SYN-A01"].id,
            "quantity": 2, "unit": "pcs",
        })
    customer = data["customers"]["SABP-SYN-K03"]
    company = env.company
    if company.currency_id.name != "EUR":
        raise UserError("Das Testprojekt benötigt eine aktive EUR-Firma.")
    # Native project defaults may leave company_id empty for shared customers.
    # Bind the fresh synthetic project and both offers to the same active company.
    project = env["project.project"].create({
        "name": sample_name, "partner_id": customer.id, "company_id": company.id,
    })
    if project.company_id != company:
        raise UserError("Die Firmenzuordnung des Testprojekts fehlt oder ist falsch.")
    orders = env["sale.order"]
    for source in ("lv", "schematic"):
        order = env["sale.order"].create({
            "partner_id": customer.id, "sab_project_id": project.id, "sab_calculation_source": source,
            "company_id": company.id,
        })
        if order.company_id != company:
            raise UserError("Die Firmenzuordnung des Testangebots fehlt oder ist falsch.")
        lines = env["sab.offer.calculation.line"]
        if source == "lv":
            lines.create({"order_id": order.id, "calculation_item_id": item.id,
                          "lv_position": "01.01.03", "quantity": 6})
        else:
            for seq, uv in ((10, "UV 5"), (110, "UV 7")):
                lines.create([
                    {"order_id": order.id, "sequence": seq, "line_type": "cabinet", "description": uv},
                    {"order_id": order.id, "sequence": seq + 10, "calculation_item_id": item.id, "quantity": 3},
                    {"order_id": order.id, "sequence": seq + 20, "line_type": "cabinet_end"},
                ])
            order.sab_calculation_line_ids._normalize_section_membership()
        orders |= order
    if len(orders) != 2 or any(order.state != "draft" for order in orders):
        raise UserError("Die beiden Musterangebote wurden nicht als Entwurf angelegt.")
    for line in orders.sab_calculation_line_ids.filtered("calculation_item_id"):
        parts = line.component_snapshot_ids
        if (len(parts) != 1 or parts.odoo_product_id != data["products"]["SABP-SYN-A01"]
                or parts.quantity_per_unit != 2 or line.unit_material_purchase <= 0):
            raise UserError("Materialzuordnung oder EK im Musterangebot fehlt.")
    return project, orders


def add_synthetic_material(batch, items):
    """Complete only the empty material sections of the three new synthetic items."""
    from odoo.exceptions import UserError

    if not batch._can_load_test_data():
        raise UserError("Diese Datenbank ist für Testdaten gesperrt.")
    by_name = {item.name: item for item in items}
    for number, unit in enumerate(("pcs", "m", "kg"), 1):
        item = by_name[f"SABP-SYN Klemme {number}"]
        if (item.legacy_source_sheet != "SABP-SYN" or item.legacy_time_minutes != 3
                or len(item.product_line_ids) != 1 or not item.product_line_ids.is_auto_montage_time):
            raise UserError("Die Musterkalkulation wurde bereits geändert.")
        article = batch.env["product.product"].search([
            ("sab_manufacturer_article_number", "=", f"SABP-SYN-A0{number}"),
        ]).ensure_one()
        item.write({"mechanical_factor": 25, "wiring_factor": 50, "testing_factor": 25})
        batch.env["sab.calculation.item.line"].create({
            "calculation_item_id": item.id, "odoo_product_id": article.id,
            "quantity": 2, "unit": unit, "sequence": 20,
        })
