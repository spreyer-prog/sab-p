"""Excel export of the server-rendered, access-filtered material matrix."""
from io import BytesIO
from decimal import Decimal, InvalidOperation

from lxml import html
import xlsxwriter
from xlsxwriter.utility import xl_rowcol_to_cell


ARTICLE_HEADER = ('Pos.', 'Artikel', 'LV / NTG', 'Optional', 'Einheit',
                  'Gesamtmenge', 'Angebots-EK', 'Aktueller EK', 'Δ Angebot',
                  'Technik-EK', 'Δ Technik', 'Bemerkung', 'Artikelnummer',
                  'Lieferant', 'Voraussichtlicher Liefertermin', 'Fehlmenge', 'Bestellung',
                  'Artikel-Ampel', 'Angebotsmenge', 'Ø Angebots-EK/Einheit',
                  'Ø aktueller EK/Einheit', 'Technikmenge', 'Ø Technik-EK/Einheit',
                  'Δ Angebot (%)', 'Δ Technik (%)', 'BMK')
COST_HEADER = ('Verteiler / Umfang', 'Materialart', 'Angebots-EK', 'Aktueller EK',
               'Δ Angebot', 'Technik-EK', 'Δ Technik', 'Δ Angebot (%)', 'Δ Technik (%)')


ARTICLE_CABINET_HEADER = (
    'Verteiler', 'Artikel', 'Einheit', 'Materialart', 'Angebotsmenge',
    'Aktuelle Menge', 'Technikmenge', 'Angebots-EK', 'Aktueller EK',
    'Δ Angebot', 'Technik-EK', 'Δ Technik', 'Materialschlüssel',
    'Δ Angebot (%)', 'Δ Technik (%)',
)


def _matrix_tables(markup):
    """Reject warnings, legacy summaries and unexpected table shapes."""
    if not markup:
        raise ValueError('Keine Materialmatrix vorhanden.')
    root = html.fragment_fromstring(str(markup), create_parent='div')
    tables = root.xpath('.//table[not(ancestor::table)]')
    if len(tables) not in (2, 3):
        raise ValueError('Keine vollständige Materialmatrix vorhanden.')
    result = []
    for index, table in enumerate(tables):
        headers = tuple(cell.text_content() for cell in table.xpath('./thead/tr/th'))
        if index == 0:
            # The supplementary bulk-edit link is a UI command, not the
            # article description. Keep the actual product/supplier/quantity
            # link text and all business data, including identical note text.
            for action in table.xpath("./tbody/tr/td[2]/a[starts-with(@href, '#sab-matrix/technical-all/0/')]"):
                action.drop_tree()
        rows = [tuple(cell.text_content() for cell in tr.xpath('./td'))
                for tr in table.xpath('./tbody/tr')]
        if any(len(row) != len(headers) for row in rows):
            raise ValueError('Materialmatrix enthält unvollständige Zeilen.')
        result.append((headers, rows))
    if (result[0][0][:len(ARTICLE_HEADER)] != ARTICLE_HEADER
            or result[1][0] != COST_HEADER
            or (len(result) == 3 and result[2][0] != ARTICLE_CABINET_HEADER)):
        raise ValueError('Materialmatrix enthält unbekannte Spalten.')
    return result


def _number(value):
    try:
        parsed = Decimal(value)
    except InvalidOperation:
        return None
    if not parsed.is_finite() or abs(parsed) > Decimal('1e100'):
        return None
    return float(parsed)


def _format_numeric_delta(sheet, col, row_count, positive, negative):
    if not row_count:
        return
    cell = xl_rowcol_to_cell(1, col, col_abs=True)
    for operator, style in (('>', positive), ('<', negative)):
        sheet.conditional_format(1, col, row_count, col, {
            'type': 'formula', 'criteria': '=AND(ISNUMBER(%s),%s%s0)' % (cell, cell, operator),
            'format': style,
        })


def matrix_workbook(markup, currency, *, require_article_detail=False):
    """Preserve displayed rows, unknown values and references; no data formulas.

    Amounts are the displayed, rounded values, not a new cost calculation.
    Only structurally known numeric columns are converted to Excel numbers.
    All other text, including article numbers, is stored verbatim as text.
    """
    tables = _matrix_tables(markup)
    if require_article_detail and len(tables) != 3:
        raise ValueError('Artikel-EK je Verteiler fehlen in der Materialmatrix.')
    if not currency or not currency.isascii() or not currency.isalpha() or len(currency) != 3:
        raise ValueError('Ungültige Währung der Materialmatrix.')
    # Header + at most 1,048,575 rows; no silent truncation.
    if any(len(h) > 16384 or len(r) > 1048575 for h, r in tables):
        raise ValueError('Materialmatrix überschreitet die Excel-Grenzen.')
    if any(len(value) > 32767 for headers, _ in tables for value in headers):
        raise ValueError('Materialmatrix enthält einen zu langen Excel-Spaltenkopf.')
    stream = BytesIO()
    with xlsxwriter.Workbook(stream, {'in_memory': True, 'strings_to_formulas': False,
                                      'strings_to_urls': False}) as book:
        header = book.add_format({'bold': True, 'bg_color': '#E4E7EB', 'text_wrap': True})
        text = book.add_format({'text_wrap': True, 'valign': 'top'})
        qty = book.add_format({'num_format': '0.###############', 'valign': 'top'})
        money = book.add_format({'num_format': '0.00 "' + currency + '"', 'valign': 'top'})
        unit_money = book.add_format({'num_format': '0.0000 "' + currency + '"', 'valign': 'top'})
        percent = book.add_format({'num_format': '+0.00%;-0.00%;0.00%', 'valign': 'top'})
        positive = book.add_format({'font_color': '#B91C1C'})
        negative = book.add_format({'font_color': '#15803D'})
        for index, (headers, rows) in enumerate(tables):
            sheet = book.add_worksheet(('Material', 'Verteiler-EK', 'Artikel-Verteiler-EK')[index])
            sheet.freeze_panes(1, 2)
            sheet.set_landscape()
            sheet.set_paper(9)
            if index in (0, 2):
                # Cabinet count is dynamic. Do not shrink every article and
                # cabinet onto a single A4 page; repeat identity columns on
                # horizontal pages at normal scale, then continue downwards.
                sheet.set_print_scale(100)
                sheet.print_across()
            else:
                sheet.fit_to_pages(1, 0)
            sheet.repeat_rows(0)
            sheet.repeat_columns(0, 1)
            sheet.set_footer('&LMaterialmatrix – interner Arbeitsstand&RSeite &P / &N')
            sheet.set_column(0, len(headers) - 1, 18)
            sheet.set_column(1, 1, 35)
            if index == 0:
                sheet.set_column(0, 0, 8)
                sheet.set_column(11, 11, 35)
                sheet.set_column(13, 14, 35)
                sheet.set_column(16, 17, 25)
            else:
                sheet.set_column(0, 0, 35)
            sheet.set_row(0, 34)
            sheet.write_row(0, 0, headers, header)
            money_cols = (set(range(6, 11)) if index == 0 else
                          set(range(7, 12)) if index == 2 else set(range(2, 7)))
            unit_money_cols = {19, 20, 22} if index == 0 else set()
            qty_cols = ({0, 5, 15, 18, 21} | set(range(len(ARTICLE_HEADER), len(headers)))) if index == 0 else ({4, 5, 6} if index == 2 else set())
            percent_cols = {23, 24} if index == 0 else {13, 14} if index == 2 else {7, 8}
            delta_cols = ((8, 10) if index == 0 else ((9, 11) if index == 2 else (4, 6))) + tuple(sorted(percent_cols))
            for row_idx, values in enumerate(rows, 1):
                for col, value in enumerate(values):
                    if len(value) > 32767:
                        raise ValueError('Materialmatrix enthält einen zu langen Excel-Zelltext.')
                    amount = None
                    if col in money_cols | unit_money_cols and value.endswith(' ' + currency):
                        amount = _number(value[:-(len(currency) + 1)])
                    elif col in percent_cols and value.endswith(' %'):
                        parsed = _number(value[:-2])
                        amount = parsed / 100 if parsed is not None else None
                    elif col in qty_cols:
                        amount = _number(value)
                    if amount is not None:
                        cell_format = (percent if col in percent_cols else unit_money if col in unit_money_cols
                                       else money if col in money_cols else qty)
                        sheet.write_number(row_idx, col, amount, cell_format)
                    else:
                        sheet.write_string(row_idx, col, value, text)
            sheet.autofilter(0, 0, len(rows), len(headers) - 1)
            sheet.print_area(0, 0, len(rows), len(headers) - 1)
            for col in delta_cols:
                _format_numeric_delta(sheet, col, len(rows), positive, negative)
    return stream.getvalue()
