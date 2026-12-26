"""Printable internal material matrix using the existing export data contract."""
from html import escape

from .sab_material_matrix_export import ARTICLE_HEADER, _matrix_tables


_STYLE = '''
@page { size: A4 landscape; margin: 10mm; }
* { box-sizing: border-box; }
body { font: 10pt Arial, sans-serif; color: #17212b; margin: 16px; }
h1 { font-size: 16pt; margin: 0 0 8px; overflow-wrap: anywhere; }
h2 { font-size: 12pt; margin: 0 0 8px; }
p { margin: 0 0 10px; }
section { margin-bottom: 24px; }
table { border-collapse: collapse; table-layout: fixed; width: 100%; }
th, td { border: 1px solid #aeb8c2; padding: 4px; vertical-align: top;
         overflow-wrap: anywhere; white-space: pre-wrap; }
th { background: #e4e7eb; font-weight: bold; text-align: left; }
thead { display: table-header-group; }
tr { break-inside: avoid; page-break-inside: avoid; }
@media print {
  body { margin: 0; }
  .screen-only { display: none; }
  section + section { break-before: page; page-break-before: always; }
}
'''


def _chunks(columns, width):
    return [columns[start:start + width] for start in range(0, len(columns), width)]


def _print_panels(tables):
    headers, rows = tables[0]
    identity = [0, 1, 12]
    fixed = len(ARTICLE_HEADER)
    ordinary = [i for i in range(fixed) if i not in identity]
    for number, columns in enumerate(_chunks(ordinary, 5), 1):
        yield f'Artikel / Stammdaten und Kosten – Teil {number}', headers, rows, identity + columns
    # Repeat article identity, unit and total on every cabinet panel.
    for number, columns in enumerate(_chunks(list(range(fixed, len(headers))), 4), 1):
        yield f'Verteilermengen – Teil {number}', headers, rows, identity + [4, 5] + columns
    for index, (headers, rows) in enumerate(tables[1:], 1):
        identity = [0, 1] if index == 1 else [0, 1, 2, 3]
        label = 'Verteiler-EK' if index == 1 else 'Artikel-EK je Verteiler'
        remaining = [i for i in range(len(headers)) if i not in identity]
        for number, columns in enumerate(_chunks(remaining, 5), 1):
            yield f'{label} – Teil {number}', headers, rows, identity + columns


def material_matrix_print(markup, title):
    """Return inert HTML; all business cells are escaped, never copied as HTML."""
    tables = _matrix_tables(markup)
    if len(tables) != 3:
        raise ValueError('Artikel-EK je Verteiler fehlen in der Materialmatrix.')
    heading = escape(str(title))
    parts = ['<!doctype html><html lang="de"><head><meta charset="utf-8">',
             '<title>Materialmatrix – ', heading, '</title><style>', _STYLE,
             '</style></head><body>',
             '<p class="screen-only">Drucken oder als PDF speichern: Strg+P / Cmd+P. ',
             'A4 quer ist voreingestellt. Jede Spaltengruppe enthält die Artikelidentität.</p>']
    for label, headers, rows, columns in _print_panels(tables):
        parts.extend(['<section><h1>Materialmatrix – ', heading,
                      '</h1><p>Interner Arbeitsstand · keine Lieferantenunterlage</p><h2>',
                      escape(label), '</h2><table><thead><tr>'])
        parts.extend('<th>' + escape(headers[i]) + '</th>' for i in columns)
        parts.append('</tr></thead><tbody>')
        for row in rows:
            parts.append('<tr>')
            parts.extend('<td>' + escape(row[i]) + '</td>' for i in columns)
            parts.append('</tr>')
        parts.append('</tbody></table></section>')
    parts.append('</body></html>')
    return ''.join(parts)
