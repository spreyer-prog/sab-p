"""Private company templates. Preserve all unrelated OOXML parts, including VBA."""
from hashlib import sha256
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


def workbook(raw, name, values, checks, plate, materials):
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
                elif title == 'Ordner':
                    for addr, target in [('A4','B6'),('A7','B7'),('A10','B9'),('A15','B11')]:
                        root.find(f".//{NS}c[@r='{addr}']/{NS}f").text = 'Allgemein!'+target
                if title in MEDIA:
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
            elif i == 1 and name.endswith('.xlsm'):
                fields = dict(zip(('G13','G14','G15','G17'), (values[3],values[0],values[1],values[2])))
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


def package(data, values, checks, plate, materials):
    output = BytesIO()
    with ZipFile(output, 'w', ZIP_DEFLATED) as out:
        for name, raw in templates(data):
            out.writestr(name, workbook(raw, name, values, checks, plate, materials))
        out.writestr('Druckhinweise.txt', '\n'.join(
            f'{title}: {device}, {w} × {h} mm' for title,(w,h,device) in MEDIA.items()
        ) + '\nDrucker je Blatt in Excel wählen. Etikettenformat im Treiber prüfen.\n'
            'Arbeitskopie. Freigaben nur im Prüfprozess. Messprotokoll bei Bedarf.\n'
            f'Materialliste: {len(materials)} zugeordnete Bestellpositionen.\n')
    return output.getvalue()
