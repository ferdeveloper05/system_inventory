import csv
import io
import re
import zipfile
from dataclasses import dataclass
from typing import Any, List, Optional, Sequence
from xml.sax.saxutils import escape


_INVALID_XML_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


def _sanitize_xml_text(value: Any) -> str:
    """Convierte cualquier valor a texto seguro para XML 1.0."""
    if value is None:
        return ""
    text = str(value)
    return _INVALID_XML_CHARS_RE.sub("", text)


def _col_index_to_letter(idx: int) -> str:
    """Convierte índice 1-based de columna (1 -> A, 27 -> AA) a notación Excel."""
    letters: List[str] = []
    while idx > 0:
        idx, rem = divmod(idx - 1, 26)
        letters.append(chr(65 + rem))
    return "".join(reversed(letters))


@dataclass
class ExcelSheet:
    """Definición de una hoja dentro de un libro .xlsx multi-hoja."""
    name: str
    headers: Sequence[str]
    rows: Sequence[Sequence[Any]]
    title: Optional[str] = None
    subtitle: Optional[str] = None


def build_csv_bytes(headers: Sequence[str], rows: Sequence[Sequence[Any]]) -> bytes:
    """
    Genera un archivo CSV codificado en UTF-8 con BOM (utf-8-sig) para compatibilidad
    inmediata con Microsoft Excel, LibreOffice Calc, R, Python/Pandas y SPSS.
    """
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=",", quotechar='"', quoting=csv.QUOTE_MINIMAL, lineterminator="\r\n")
    writer.writerow([_sanitize_xml_text(h) for h in headers])
    for row in rows:
        writer.writerow(["" if val is None else _sanitize_xml_text(val) for val in row])
    return buffer.getvalue().encode("utf-8-sig")


def _build_worksheet_xml(sheet: ExcelSheet) -> str:
    """Construye el XML OOXML de una hoja de cálculo con auto-ajuste de columnas y estilos."""
    all_rows: List[tuple[int, Sequence[Any], int]] = []
    current_row = 1

    # Fila opcional de título y subtítulo
    if sheet.title:
        all_rows.append((current_row, [sheet.title], 2))
        current_row += 1
    if sheet.subtitle:
        all_rows.append((current_row, [sheet.subtitle], 3))
        current_row += 1
    if sheet.title or sheet.subtitle:
        current_row += 1  # Fila en blanco separadora

    # Encabezados de tabla (estilo 1)
    header_row_idx = current_row
    all_rows.append((current_row, sheet.headers, 1))
    current_row += 1

    # Datos (estilo 0)
    for row in sheet.rows:
        all_rows.append((current_row, row, 0))
        current_row += 1

    # Calcular anchos de columna basados en encabezados y valores (máximo 52)
    num_cols = max(len(sheet.headers), max((len(r) for r in sheet.rows), default=0), 1)
    col_widths = [12.0] * num_cols
    for c_idx, h in enumerate(sheet.headers):
        col_widths[c_idx] = max(col_widths[c_idx], min(len(_sanitize_xml_text(h)) + 4, 52))
    for row in sheet.rows[:500]:  # muestreo de primeras 500 filas para rendimiento
        for c_idx, val in enumerate(row):
            if c_idx < num_cols and val is not None:
                length = len(_sanitize_xml_text(val)) + 3
                if length > col_widths[c_idx]:
                    col_widths[c_idx] = min(length, 52)

    cols_xml = "".join(
        f'<col min="{i + 1}" max="{i + 1}" width="{col_widths[i]:.1f}" customWidth="1"/>'
        for i in range(num_cols)
    )

    rows_xml_parts: List[str] = []
    for r_num, row_vals, style_id in all_rows:
        cells_xml: List[str] = []
        for c_idx, val in enumerate(row_vals):
            cell_ref = f"{_col_index_to_letter(c_idx + 1)}{r_num}"
            if val is None or val == "":
                cells_xml.append(f'<c r="{cell_ref}" s="{style_id}"/>')
            elif isinstance(val, bool):
                text = "SÍ" if val else "NO"
                cells_xml.append(
                    f'<c r="{cell_ref}" s="{style_id}" t="inlineStr"><is><t>{escape(text)}</t></is></c>'
                )
            elif isinstance(val, (int, float)) and style_id == 0:
                cells_xml.append(f'<c r="{cell_ref}" s="{style_id}" t="n"><v>{val}</v></c>')
            else:
                text = escape(_sanitize_xml_text(val))
                cells_xml.append(
                    f'<c r="{cell_ref}" s="{style_id}" t="inlineStr"><is><t xml:space="preserve">{text}</t></is></c>'
                )
        ht_attr = ' ht="24" customHeight="1"' if style_id == 1 else ""
        rows_xml_parts.append(f'<row r="{r_num}"{ht_attr}>{"".join(cells_xml)}</row>')

    last_col_letter = _col_index_to_letter(num_cols)
    last_row_num = max(current_row - 1, header_row_idx)
    autofilter_xml = (
        f'<autoFilter ref="A{header_row_idx}:{last_col_letter}{last_row_num}"/>'
        if len(sheet.headers) > 0
        else ""
    )

    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        '<sheetViews><sheetView workbookViewId="0">'
        f'<pane ySplit="{header_row_idx}" topLeftCell="A{header_row_idx + 1}" activePane="bottomLeft" state="frozen"/>'
        '</sheetView></sheetViews>'
        '<sheetFormatPr defaultRowHeight="18"/>'
        f"<cols>{cols_xml}</cols>"
        f'<sheetData>{"".join(rows_xml_parts)}</sheetData>'
        f"{autofilter_xml}"
        "</worksheet>"
    )


def _sanitize_sheet_name(name: str, used: set[str]) -> str:
    """Reglas Excel para nombres de pestaña: máx 31 chars y sin []:*?/\\."""
    clean = re.sub(r"[\[\]:*?/\\]", "_", name).strip() or "Hoja"
    clean = clean[:31]
    base = clean
    counter = 1
    while clean.lower() in used:
        suffix = f"_{counter}"
        clean = f"{base[: 31 - len(suffix)]}{suffix}"
        counter += 1
    used.add(clean.lower())
    return clean


def build_xlsx_bytes(sheets: Sequence[ExcelSheet]) -> bytes:
    """
    Genera un archivo .xlsx (Office Open XML) multi-hoja válido usando únicamente
    la librería estándar de Python. Compatible con Excel, LibreOffice, Google Sheets y Pandas.
    """
    if not sheets:
        sheets = [ExcelSheet(name="Datos", headers=["Sin datos"], rows=[])]

    used_names: set[str] = set()
    normalized_sheets = [
        ExcelSheet(
            name=_sanitize_sheet_name(s.name, used_names),
            headers=s.headers,
            rows=s.rows,
            title=s.title,
            subtitle=s.subtitle,
        )
        for s in sheets
    ]

    content_types_overrides = "".join(
        f'<Override PartName="/xl/worksheets/sheet{i + 1}.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        for i in range(len(normalized_sheets))
    )
    content_types_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        '<Override PartName="/xl/styles.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
        f"{content_types_overrides}"
        "</Types>"
    )

    root_rels_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
        'Target="xl/workbook.xml"/>'
        "</Relationships>"
    )

    sheets_decl = "".join(
        f'<sheet name="{escape(s.name)}" sheetId="{i + 1}" r:id="rId{i + 1}"/>'
        for i, s in enumerate(normalized_sheets)
    )
    workbook_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        f"<sheets>{sheets_decl}</sheets>"
        "</workbook>"
    )

    wb_rels_items = "".join(
        f'<Relationship Id="rId{i + 1}" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
        f'Target="worksheets/sheet{i + 1}.xml"/>'
        for i in range(len(normalized_sheets))
    )
    styles_rel_id = len(normalized_sheets) + 1
    workbook_rels_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        f"{wb_rels_items}"
        f'<Relationship Id="rId{styles_rel_id}" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" '
        'Target="styles.xml"/>'
        "</Relationships>"
    )

    # Estilos:
    # 0 = normal, 1 = header tabla (fondo #1E293B texto blanco negrita),
    # 2 = título (negrita 13pt), 3 = subtítulo (gris 10pt itálica)
    styles_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        '<fonts count="4">'
        '<font><sz val="10"/><color rgb="FF1E293B"/><name val="Calibri"/></font>'
        '<font><b/><sz val="10"/><color rgb="FFFFFFFF"/><name val="Calibri"/></font>'
        '<font><b/><sz val="13"/><color rgb="FF0F172A"/><name val="Calibri"/></font>'
        '<font><i/><sz val="10"/><color rgb="FF475569"/><name val="Calibri"/></font>'
        "</fonts>"
        '<fills count="3">'
        '<fill><patternFill patternType="none"/></fill>'
        '<fill><patternFill patternType="gray125"/></fill>'
        '<fill><patternFill patternType="solid"><fgColor rgb="FF1E293B"/></patternFill></fill>'
        "</fills>"
        '<borders count="2">'
        '<border><left/><right/><top/><bottom/><diagonal/></border>'
        '<border>'
        '<left style="thin"><color rgb="FFCBD5E1"/></left>'
        '<right style="thin"><color rgb="FFCBD5E1"/></right>'
        '<top style="thin"><color rgb="FFCBD5E1"/></top>'
        '<bottom style="thin"><color rgb="FFCBD5E1"/></bottom>'
        "<diagonal/>"
        "</border>"
        "</borders>"
        '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
        '<cellXfs count="4">'
        '<xf numFmtId="0" fontId="0" fillId="0" borderId="1" xfId="0" applyBorder="1"/>'
        '<xf numFmtId="0" fontId="1" fillId="2" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1">'
        '<alignment horizontal="left" vertical="center"/>'
        "</xf>"
        '<xf numFmtId="0" fontId="2" fillId="0" borderId="0" xfId="0" applyFont="1"/>'
        '<xf numFmtId="0" fontId="3" fillId="0" borderId="0" xfId="0" applyFont="1"/>'
        "</cellXfs>"
        "</styleSheet>"
    )

    out = io.BytesIO()
    with zipfile.ZipFile(out, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types_xml.encode("utf-8"))
        zf.writestr("_rels/.rels", root_rels_xml.encode("utf-8"))
        zf.writestr("xl/workbook.xml", workbook_xml.encode("utf-8"))
        zf.writestr("xl/_rels/workbook.xml.rels", workbook_rels_xml.encode("utf-8"))
        zf.writestr("xl/styles.xml", styles_xml.encode("utf-8"))
        for idx, sheet in enumerate(normalized_sheets):
            zf.writestr(f"xl/worksheets/sheet{idx + 1}.xml", _build_worksheet_xml(sheet).encode("utf-8"))

    return out.getvalue()
