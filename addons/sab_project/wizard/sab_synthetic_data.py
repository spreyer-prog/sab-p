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
