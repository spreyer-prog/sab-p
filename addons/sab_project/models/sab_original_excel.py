"""Private company templates. Preserve all unrelated OOXML parts, including VBA."""
from hashlib import sha256
from math import isfinite
from io import BytesIO
from zipfile import ZipFile, ZIP_DEFLATED
from lxml import etree as ET

DIGESTS = {
    'VlBauartnachweis.xlsm': '20d7e32de9e739b24796bf6cc5aa09da1c71a379d218a85b750d6b20b2ec8c5d',
    'VlFertigungsordner.xlsx': 'c8c2a90098a88cd0a4074390bc07681956ed121aad5d86525e54808af192bdd1',
    'VlMaterialliste.xlsx': '5477cc84440e6e320383342d51c49fcdc8c29d4a6896e9dbb51282d75c9c0d89',
    'VlMessprotokoll.xlsm': '83ac667add019ca10a4cb345fb9f0a7dbb55aa19b43fbdd56341e567238e430f',
    'VlProtokollordner.xlsm': 'eeed9ab3e9ede8cb1fec65fb66a6fe7f28daa239bc472dd3752f169646fad1d2',
}
NS = '{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
RID = '{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id'
MEDIA = {
    'Endprüfung': (210, 297, 'DIN A4'),
    'Versand': (297, 210, 'DIN A4'),
    'Ordner': (38, 190, 'DYMO'),
    'Typenschild': (108, 150, 'Zebra CX430T'),
    'Beipack': (297, 210, 'DIN A4'),
    'Infoschild': (108, 150, 'Zebra CX430T'),
    'Kommissionierung': (210, 297, 'DIN A4'),
}


def templates(data):
    with ZipFile(BytesIO(data)) as archive:
        if sorted(archive.namelist()) != sorted(DIGESTS):
            raise ValueError('Vorlagensatz unvollständig')
        for name, digest in DIGESTS.items():
            if archive.getinfo(name).file_size > 1000000:
                raise ValueError(name)
            content = archive.read(name)
            if sha256(content).hexdigest() != digest:
                raise ValueError(name)
            yield name, content


def put(root, ref, value):
    data = root.find(NS+'sheetData')
    number = ''.join(c for c in ref if c.isdigit())
    row = data.find(f"{NS}row[@r='{number}']")
    if row is None:
        row = ET.SubElement(data, NS+'row', r=number)
    cell = row.find(f"{NS}c[@r='{ref}']")
    if cell is None:
        cell = ET.SubElement(row, NS+'c', r=ref)
        row[:] = sorted(row, key=lambda x: (len(x.get('r','')), x.get('r','')))
    for child in list(cell):
        cell.remove(child)
    cell.attrib.pop('t', None)
    if value is False or value is None or value == '':
        return
    if isinstance(value, (int, float)):
        ET.SubElement(cell, NS+'v').text = str(value)
    else:
        cell.set('t', 'inlineStr')
        ET.SubElement(ET.SubElement(cell, NS+'is'), NS+'t').text = str(value)


def refresh_print_formula_caches(root, title, values):
    """Keep the original formulas, but also populate their visible print caches."""
    reference, project, cabinet, customer, _responsible, delivery = (
        str(value) if value is not False and value is not None else '' for value in values)
    commission = (reference + ' - ' if reference else '') + project
    barcode = '*' + reference + '*' if reference else ''
    caches = {
        'Endprüfung': dict(I3=customer, I4=commission, I5=cabinet,
                           I67=customer, I68=commission, I69=cabinet),
        'Versand': dict(A2=reference, A3=customer, A4=project, A5=cabinet),
        'Ordner': dict(A4=reference, A7=project, A10=customer, A15=delivery,
                       A22=barcode, A23=barcode, A24=barcode, A25=reference),
        'Typenschild': dict(F5=reference, B6=cabinet),
        'Beipack': dict(A4=customer, A5=reference, A6=project),
        'Kommissionierung': dict(A2=reference, F2=reference, A4=project, F4=project,
                                F6=cabinet, A9=reference, A10=project,
                                **{f'A{r}': reference for r in (12,15,18,21,24)},
                                **{f'F{r}': cabinet for r in (12,15,18,21,24)},
                                **{f'A{r}': project for r in (13,16,19,22,25)}),
    }.get(title, {})
    for addr, value in caches.items():
        cell = root.find(f".//{NS}c[@r='{addr}']")
        if cell is None or cell.find(NS+'f') is None:
            raise ValueError(f'Originalformel fehlt: {title}/{addr}')
        formula = cell.find(NS+'f')
        # Do not let an empty order produce a misleading Code 39 *0*.
        if title == 'Ordner' and addr in ('A22','A23','A24'):
            formula.text = 'IF(A25="","","*"&A25&"*")'
        elif title == 'Ordner' and addr in ('A4','A7','A10','A15'):
            target = {'A4':'B6','A7':'B7','A10':'B9','A15':'B11'}[addr]
            formula.text = f'IF(Allgemein!{target}="","",Allgemein!{target})'
        elif title == 'Ordner' and addr == 'A25':
            formula.text = 'IF(A4="","",A4)'
        cell.set('t', 'str')
        cached = cell.find(NS+'v')
        if cached is None:
            cached = ET.SubElement(cell, NS+'v')
        cached.text = value


def original_cover_fields(values, plate):
    """G17 is the type, not the distribution; G15 is a two-row merged cell."""
    project = ' / '.join(str(v) for v in (values[1], values[2]) if v)
    return dict(G13=values[3], G14=values[0], G15=project, G17=plate.get('B5') or False)


def protocol_matches_print_identity(snapshot, identity, serial, expected_serial):
    names = ('project_reference', 'project_name', 'customer_name', 'cabinet_name')
    return bool(snapshot and serial == expected_serial and all(
        name in snapshot and (snapshot[name] or False) == (identity[name] or False)
        for name in names))


def original_print_profile(profile):
    """Normalize a readable profile without guessing unsupported Excel settings."""
    if not isinstance(profile, dict) or profile.get('problem'):
        return None
    keys = ('width_mm', 'height_mm', 'margin_top_mm', 'margin_bottom_mm',
            'margin_left_mm', 'margin_right_mm', 'scale_percent')
    if any(type(profile.get(key)) not in (int, float) or not isfinite(profile[key]) for key in keys):
        return None
    orientation = profile.get('orientation')
    paper = profile.get('paper_kind')
    if orientation not in ('portrait', 'landscape') or paper not in ('a4', 'custom'):
        return None
    short, long = sorted((profile['width_mm'], profile['height_mm']))
    width, height = (long, short) if orientation == 'landscape' else (short, long)
    if short <= 0 or (paper == 'a4' and (short, long) != (210, 297)):
        return None
    margins = [profile[key] for key in keys[2:6]]
    scale, copies = profile['scale_percent'], profile.get('copies')
    printer = profile.get('printer_name')
    if (any(value < 0 for value in margins) or margins[0] + margins[1] >= height
            or margins[2] + margins[3] >= width or not 10 <= scale <= 200 or scale != int(scale)
            or type(copies) is not int or not 1 <= copies <= 20
            or not isinstance(printer, str) or not printer.strip() or len(printer.splitlines()) != 1):
        return None
    return dict(profile, width_mm=width, height_mm=height, scale_percent=int(scale),
                printer_name=printer.strip())


def apply_original_print_profile(root, raw_profile):
    """Apply geometry to the exported worksheet, never alter its print area or VBA."""
    profile = original_print_profile(raw_profile)
    if profile is None:
        return False
    setup = root.find(NS+'pageSetup')
    if setup is None:
        raise ValueError('Originalblatt ohne Seiteneinrichtung')
    setup.attrib.pop(RID, None)  # workstation-specific cached driver settings
    for key in ('paperSize', 'paperWidth', 'paperHeight', 'paperUnits'):
        setup.attrib.pop(key, None)
    setup.attrib.update({'orientation': profile['orientation'], 'copies': str(profile['copies']),
                         'usePrinterDefaults': '0'})
    if profile['paper_kind'] == 'a4':
        setup.set('paperSize', '9')
    else:
        setup.attrib.update({'paperWidth': f"{profile['width_mm']:g}mm",
                             'paperHeight': f"{profile['height_mm']:g}mm"})
    margins = root.find(NS+'pageMargins')
    if margins is None:
        margins = ET.Element(NS+'pageMargins', header='0', footer='0')
        root.insert(root.index(setup), margins)
    for key in ('top', 'bottom', 'left', 'right'):
        margins.set(key, format(profile['margin_'+key+'_mm'] / 25.4, '.12g'))
    # The originals use one-page fit on labels. Preserve their existing fit
    # at the standard 100% setting; non-default explicit scale overrides it.
    if profile['scale_percent'] != 100:
        props = root.find(NS+'sheetPr')
        if props is None:
            props = ET.Element(NS+'sheetPr')
            root.insert(0, props)
        fit = props.find(NS+'pageSetUpPr')
        if fit is None:
            fit = ET.SubElement(props, NS+'pageSetUpPr')
        fit.set('fitToPage', '0')
        for key in ('fitToWidth', 'fitToHeight'):
            setup.attrib.pop(key, None)
        setup.set('scale', str(profile['scale_percent']))
    return True


def original_print_instructions(profiles, material_count):
    rows = ['VlFertigungsordner.xlsx – Druckeinstellungen je Originalblatt']
    for title, (w, h, device) in MEDIA.items():
        raw = profiles.get(title)
        profile = original_print_profile(raw)
        if profile is None:
            problem = (raw.get('problem') if isinstance(raw, dict) else None)
            rows.append(f'{title}: {device}, {w} × {h} mm – Originalstandard; '
                        + (problem or 'kein gültiges Excel-Druckprofil; Drucker prüfen'))
            continue
        scale = ('Original-Skalierung / Seitenanpassung' if profile['scale_percent'] == 100
                 else str(profile['scale_percent']) + ' %')
        rows.append(f"{title}: {profile['printer_name']}, {profile['width_mm']:g} × "
                    f"{profile['height_mm']:g} mm, {profile['copies']} Exemplar(e), {scale}; "
                    f"Ränder oben/unten/links/rechts: {profile['margin_top_mm']:g}/"
                    f"{profile['margin_bottom_mm']:g}/{profile['margin_left_mm']:g}/"
                    f"{profile['margin_right_mm']:g} mm")
    rows.extend(['Drucker je Blatt in Excel wählen. Etikettenformat und Exemplare im Treiber prüfen.',
                 'Die gültigen Profile sind in der Arbeitskopie als Seiteneinstellungen hinterlegt.',
                 'Druckername ist eine Zuordnungshilfe, keine automatische Druckerwahl oder Druckauslösung.',
                 'Endprüfung enthält Fertigungsprüfung und Endkontrolle auf einem Originalblatt.',
                 'Bei unterschiedlichen Profilen die getrennten nativen PDF-Blätter verwenden.',
                 'Arbeitskopie. Freigaben nur im Prüfprozess. Messprotokoll bei Bedarf.',
                 'VBA der Originaldateien bleibt erhalten; keine automatische Makroausführung.',
                 f'Materialliste: {material_count} zugeordnete Bestellpositionen.'])
    return '\n'.join(rows) + '\n'


def workbook(raw, name, values, checks, plate, materials, profiles=None):
    buf = BytesIO()
    with ZipFile(BytesIO(raw)) as src, ZipFile(buf, 'w', ZIP_DEFLATED) as out:
        book = ET.fromstring(src.read('xl/workbook.xml'))
        sheets = book.find(NS+'sheets')
        factory = name == 'VlFertigungsordner.xlsx'
        if factory:
            book.find('.//'+NS+'workbookView').set('activeTab', '3')
        calc = book.find(NS+'calcPr')
        if calc is not None:
            calc.attrib.update({'fullCalcOnLoad':'1', 'calcMode':'auto', 'forceFullCalc':'1'})
        changes = {'xl/workbook.xml': book}
        for i, sheet in enumerate(sheets, 1):
            title = sheet.get('name')
            path = f'xl/worksheets/sheet{i}.xml'
            root = ET.fromstring(src.read(path))
            fields = {}
            if factory:
                view = root.find('.//'+NS+'sheetView')
                if view is not None:
                    view.set('tabSelected', '1' if title == 'Endprüfung' else '0')
                if title not in MEDIA:
                    sheet.set('state', 'hidden')
                if title == 'Allgemein':
                    fields = dict(zip(('B6','B7','B8','B9','B10','B11'), values))
                elif title == 'Endprüfung':
                    fields = checks
                elif title == 'Typenschild':
                    fields = plate
                elif title == 'Kommissionierung':
                    fields = {'A6':values[2], 'F9':values[2]}
                if title in MEDIA:
                    refresh_print_formula_caches(root, title, values)
                    w, h, device = MEDIA[title]
                    setup = root.find(NS+'pageSetup')
                    setup.set('orientation', 'landscape' if w > h else 'portrait')
                    if device != 'DIN A4':
                        setup.attrib.pop(RID, None)
                        setup.attrib.pop('paperSize', None)
                        setup.attrib.pop('scale', None)
                        setup.attrib.update({'paperWidth':f'{w}mm','paperHeight':f'{h}mm',
                                             'fitToWidth':'1','fitToHeight':'1'})
                        props = root.find(NS+'sheetPr')
                        if props is None:
                            props = ET.Element(NS+'sheetPr')
                            root.insert(0, props)
                        fit = props.find(NS+'pageSetUpPr')
                        if fit is None:
                            fit = ET.SubElement(props, NS+'pageSetUpPr')
                        fit.set('fitToPage','1')
                    apply_original_print_profile(root, (profiles or {}).get(title))
            elif i == 1 and name.endswith('.xlsm'):
                fields = original_cover_fields(values, plate)
            elif title == '(Verteiler)':
                fields = {'B1':values[3],'B2':values[1],'B3':values[2]}
                for pos, items in enumerate(materials, 8):
                    fields.update({col+str(pos):v for col,v in zip('ABCDE',items)})
                root.find(NS+'dimension').set('ref', f'A1:E{7+len(materials)}')
            for addr, value in fields.items():
                put(root, addr, value)
            if fields or factory:
                changes[path] = root
        for path in src.namelist():
            out.writestr(path, ET.tostring(changes[path], encoding='UTF-8', xml_declaration=True,
                                          standalone=True) if path in changes else src.read(path))
    return buf.getvalue()


def package(data, values, checks, plate, materials, profiles=None):
    output = BytesIO()
    with ZipFile(output, 'w', ZIP_DEFLATED) as out:
        for name, raw in templates(data):
            out.writestr(name, workbook(raw, name, values, checks, plate, materials, profiles))
        out.writestr('Druckhinweise.txt', original_print_instructions(profiles or {}, len(materials)))
    return output.getvalue()



def package_cabinets(count, entries):
    """One original folder per physical cabinet; reject incomplete/duplicate sets."""
    if type(count) is not int or count < 1:
        raise ValueError('Ungültige Schrankanzahl.')
    output = BytesIO()
    seen = set()
    with ZipFile(output, 'w', ZIP_DEFLATED) as archive:
        for number, content in entries:
            if type(number) is not int or not 1 <= number <= count or number in seen:
                raise ValueError('Schrankzuordnung nicht eindeutig.')
            if not isinstance(content, bytes) or not content:
                raise ValueError('Fertigungsmappe fehlt.')
            seen.add(number)
            archive.writestr('Schrank-%03d.zip' % number, content)
        if len(seen) != count:
            raise ValueError('Nicht alle physischen Schränke sind vorhanden.')
    return output.getvalue()
