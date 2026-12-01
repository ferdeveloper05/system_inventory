import zlib
from dataclasses import dataclass
from typing import Any, List, Optional, Sequence, Tuple


# A4 Landscape en puntos tipográficos (1 pt = 1/72 in)
PAGE_WIDTH = 841.89
PAGE_HEIGHT = 595.28
MARGIN_X = 34.0
MARGIN_TOP = 32.0
MARGIN_BOTTOM = 38.0
CONTENT_WIDTH = PAGE_WIDTH - 2 * MARGIN_X


_UNICODE_REPLACEMENTS = {
    "\u2192": "->",
    "\u2190": "<-",
    "\u2014": "-",
    "\u2013": "-",
    "\u2022": "*",
    "\u00b7": "|",
    "\u201c": '"',
    "\u201d": '"',
    "\u2018": "'",
    "\u2019": "'",
    "\u2026": "...",
    "\u00a0": " ",
}


def _to_pdf_bytes_str(text: Any) -> bytes:
    """Convierte texto Python a bytes seguros en WinAnsiEncoding para literales PDF (...)."""
    raw = "" if text is None else str(text)
    for k, v in _UNICODE_REPLACEMENTS.items():
        raw = raw.replace(k, v)
    encoded = raw.encode("cp1252", errors="replace")
    # Escapar \, ( y )
    out = bytearray()
    for b in encoded:
        if b in (92, 40, 41):  # '\', '(', ')'
            out.append(92)
            out.append(b)
        elif b < 32 and b not in (9, 10, 13):
            out.append(32)
        else:
            out.append(b)
    return bytes(out)


def _approx_text_width(text: str, font_size: float, bold: bool = False) -> float:
    """Estimación conservadora del ancho de cadena en Helvetica."""
    factor = 0.56 if bold else 0.51
    return len(text) * font_size * factor


def _wrap_text(text: Any, max_width: float, font_size: float, bold: bool = False) -> List[str]:
    """Divide un texto en líneas que quepan dentro de max_width."""
    s = "" if text is None else str(text).strip()
    if not s:
        return [""]
    for k, v in _UNICODE_REPLACEMENTS.items():
        s = s.replace(k, v)

    max_chars = max(int(max_width / (font_size * (0.56 if bold else 0.51))), 4)
    lines: List[str] = []
    for paragraph in s.splitlines() or [""]:
        words = paragraph.split(" ")
        current = ""
        for word in words:
            if not word:
                continue
            # Cortar palabras ultra largas (ej. códigos/URLs)
            while len(word) > max_chars:
                if current:
                    lines.append(current)
                    current = ""
                lines.append(word[:max_chars])
                word = word[max_chars:]
            candidate = f"{current} {word}".strip() if current else word
            if len(candidate) <= max_chars:
                current = candidate
            else:
                if current:
                    lines.append(current)
                current = word
        if current or not lines:
            lines.append(current)
    return lines or [""]


@dataclass
class PdfKpiCard:
    label: str
    value: str
    subtext: str = ""


class PDFReportBuilder:
    """
    Generador de documentos PDF 1.4 nativo en librería estándar Python (zlib).
    Diseñado para reportes analíticos tabulares en orientación A4 apaisada.
    """

    def __init__(
        self,
        title: str,
        subtitle: str,
        meta_lines: Sequence[str],
        accent_rgb: Tuple[float, float, float] = (0.06, 0.46, 0.36),
    ) -> None:
        self.title = title
        self.subtitle = subtitle
        self.meta_lines = list(meta_lines)
        self.accent_rgb = accent_rgb
        self.pages: List[List[bytes]] = []
        self.current_cmds: List[bytes] = []
        self.y = PAGE_HEIGHT - MARGIN_TOP
        self._start_new_page(is_first=True)

    def _cmd(self, s: str) -> None:
        self.current_cmds.append(s.encode("ascii"))

    def _draw_text(
        self,
        x: float,
        y: float,
        text: Any,
        size: float = 9.0,
        bold: bool = False,
        rgb: Tuple[float, float, float] = (0.06, 0.09, 0.16),
        align: str = "L",
        box_width: Optional[float] = None,
    ) -> None:
        font_ref = "/F2" if bold else "/F1"
        txt_str = "" if text is None else str(text)
        draw_x = x
        if box_width is not None and align in ("R", "C"):
            w = _approx_text_width(txt_str, size, bold=bold)
            if align == "R":
                draw_x = max(x, x + box_width - w)
            elif align == "C":
                draw_x = max(x, x + (box_width - w) / 2.0)

        r, g, b = rgb
        raw_bytes = _to_pdf_bytes_str(txt_str)
        self.current_cmds.append(
            b"BT "
            + f"{font_ref} {size:.2f} Tf {r:.3f} {g:.3f} {b:.3f} rg 1 0 0 1 {draw_x:.2f} {y:.2f} Tm (".encode("ascii")
            + raw_bytes
            + b") Tj ET"
        )

    def _draw_rect(
        self,
        x: float,
        y_bottom: float,
        w: float,
        h: float,
        fill_rgb: Optional[Tuple[float, float, float]] = None,
        stroke_rgb: Optional[Tuple[float, float, float]] = None,
        line_width: float = 0.6,
    ) -> None:
        parts: List[str] = ["q"]
        if stroke_rgb is not None:
            parts.append(f"{line_width:.2f} w {stroke_rgb[0]:.3f} {stroke_rgb[1]:.3f} {stroke_rgb[2]:.3f} RG")
        if fill_rgb is not None:
            parts.append(f"{fill_rgb[0]:.3f} {fill_rgb[1]:.3f} {fill_rgb[2]:.3f} rg")
        parts.append(f"{x:.2f} {y_bottom:.2f} {w:.2f} {h:.2f} re")
        if fill_rgb is not None and stroke_rgb is not None:
            parts.append("B")
        elif fill_rgb is not None:
            parts.append("f")
        else:
            parts.append("S")
        parts.append("Q")
        self._cmd(" ".join(parts))

    def _draw_line(
        self,
        x1: float,
        y1: float,
        x2: float,
        y2: float,
        rgb: Tuple[float, float, float] = (0.80, 0.84, 0.88),
        width: float = 0.7,
    ) -> None:
        self._cmd(
            f"q {width:.2f} w {rgb[0]:.3f} {rgb[1]:.3f} {rgb[2]:.3f} RG "
            f"{x1:.2f} {y1:.2f} m {x2:.2f} {y2:.2f} l S Q"
        )

    def _start_new_page(self, is_first: bool = False) -> None:
        if self.current_cmds:
            self.pages.append(self.current_cmds)
        self.current_cmds = []

        if is_first:
            header_h = 46.0
            y_bot = PAGE_HEIGHT - MARGIN_TOP - header_h
            self._draw_rect(MARGIN_X, y_bot, CONTENT_WIDTH, header_h, fill_rgb=self.accent_rgb)
            self._draw_text(
                MARGIN_X + 14,
                y_bot + 26,
                self.title,
                size=14.0,
                bold=True,
                rgb=(1.0, 1.0, 1.0),
            )
            self._draw_text(
                MARGIN_X + 14,
                y_bot + 11,
                self.subtitle,
                size=8.5,
                bold=False,
                rgb=(0.90, 0.96, 0.94),
            )
            meta_y = y_bot + 28
            for line in self.meta_lines[:2]:
                self._draw_text(
                    MARGIN_X + CONTENT_WIDTH - 250,
                    meta_y,
                    line,
                    size=8.0,
                    bold=False,
                    rgb=(0.95, 0.98, 1.0),
                    align="R",
                    box_width=236,
                )
                meta_y -= 12
            self.y = y_bot - 12
        else:
            y_top = PAGE_HEIGHT - MARGIN_TOP
            self._draw_text(
                MARGIN_X,
                y_top - 10,
                f"{self.title} (Continuación)",
                size=9.5,
                bold=True,
                rgb=(0.20, 0.25, 0.33),
            )
            self._draw_line(MARGIN_X, y_top - 15, MARGIN_X + CONTENT_WIDTH, y_top - 15, width=0.8)
            self.y = y_top - 28

    def _ensure_space(self, needed_height: float) -> None:
        if self.y - needed_height < MARGIN_BOTTOM:
            self._start_new_page(is_first=False)

    def add_filters_box(self, text: str) -> None:
        lines = _wrap_text(text, CONTENT_WIDTH - 20, font_size=8.0)
        box_h = 12 + len(lines) * 11
        self._ensure_space(box_h + 8)
        y_bot = self.y - box_h
        self._draw_rect(
            MARGIN_X,
            y_bot,
            CONTENT_WIDTH,
            box_h,
            fill_rgb=(0.97, 0.98, 0.99),
            stroke_rgb=(0.80, 0.84, 0.88),
        )
        curr_y = self.y - 14
        for line in lines:
            self._draw_text(MARGIN_X + 10, curr_y, line, size=8.0, rgb=(0.20, 0.25, 0.33))
            curr_y -= 11
        self.y = y_bot - 12

    def add_kpi_cards(self, cards: Sequence[PdfKpiCard]) -> None:
        if not cards:
            return
        gap = 10.0
        n = len(cards)
        card_w = (CONTENT_WIDTH - gap * (n - 1)) / n
        card_h = 54.0
        self._ensure_space(card_h + 12)
        y_bot = self.y - card_h

        for idx, card in enumerate(cards):
            cx = MARGIN_X + idx * (card_w + gap)
            self._draw_rect(
                cx,
                y_bot,
                card_w,
                card_h,
                fill_rgb=(1.0, 1.0, 1.0),
                stroke_rgb=(0.78, 0.82, 0.87),
            )
            # Acento superior en tarjeta
            self._draw_rect(cx, y_bot + card_h - 3, card_w, 3, fill_rgb=self.accent_rgb)
            self._draw_text(
                cx + 9,
                y_bot + card_h - 14,
                card.label.upper(),
                size=7.0,
                bold=True,
                rgb=(0.39, 0.45, 0.55),
            )
            self._draw_text(
                cx + 9,
                y_bot + card_h - 33,
                card.value,
                size=14.0,
                bold=True,
                rgb=(0.06, 0.09, 0.16),
            )
            if card.subtext:
                sub_lines = _wrap_text(card.subtext, card_w - 16, font_size=7.2)
                self._draw_text(
                    cx + 9,
                    y_bot + 9,
                    sub_lines[0],
                    size=7.2,
                    rgb=(0.30, 0.37, 0.46),
                )

        self.y = y_bot - 14

    def add_section_title(self, title: str) -> None:
        self._ensure_space(28)
        self._draw_text(MARGIN_X, self.y - 10, title, size=10.5, bold=True, rgb=(0.12, 0.16, 0.23))
        self._draw_line(MARGIN_X, self.y - 15, MARGIN_X + CONTENT_WIDTH, self.y - 15, rgb=(0.82, 0.85, 0.90))
        self.y -= 24

    def add_table(
        self,
        headers: Sequence[str],
        rows: Sequence[Sequence[Any]],
        col_ratios: Sequence[float],
        alignments: Optional[Sequence[str]] = None,
        font_size: float = 7.8,
        empty_message: str = "Sin registros para los filtros seleccionados.",
    ) -> None:
        total_ratio = sum(col_ratios) or 1.0
        col_widths = [CONTENT_WIDTH * (r / total_ratio) for r in col_ratios]
        aligns = list(alignments) if alignments else ["L"] * len(headers)

        def draw_header_row() -> None:
            header_h = 20.0
            self._ensure_space(header_h + 18)
            y_bot = self.y - header_h
            self._draw_rect(
                MARGIN_X,
                y_bot,
                CONTENT_WIDTH,
                header_h,
                fill_rgb=(0.12, 0.16, 0.23),
                stroke_rgb=(0.12, 0.16, 0.23),
            )
            cx = MARGIN_X
            for idx, h_text in enumerate(headers):
                w = col_widths[idx]
                wrapped = _wrap_text(h_text.upper(), w - 8, font_size=7.3, bold=True)
                self._draw_text(
                    cx + 4,
                    y_bot + 6.5,
                    wrapped[0],
                    size=7.3,
                    bold=True,
                    rgb=(1.0, 1.0, 1.0),
                    align=aligns[idx],
                    box_width=w - 8,
                )
                cx += w
            self.y = y_bot

        draw_header_row()

        if not rows:
            empty_h = 22.0
            self._ensure_space(empty_h)
            y_bot = self.y - empty_h
            self._draw_rect(MARGIN_X, y_bot, CONTENT_WIDTH, empty_h, fill_rgb=(0.98, 0.99, 1.0), stroke_rgb=(0.82, 0.85, 0.90))
            self._draw_text(MARGIN_X + 8, y_bot + 7, empty_message, size=8.0, rgb=(0.45, 0.50, 0.58))
            self.y = y_bot - 12
            return

        line_h = font_size + 2.6
        for r_idx, row in enumerate(rows):
            wrapped_cells: List[List[str]] = []
            max_lines = 1
            for c_idx in range(len(headers)):
                val = row[c_idx] if c_idx < len(row) else ""
                lines = _wrap_text(val, col_widths[c_idx] - 8, font_size=font_size)
                wrapped_cells.append(lines)
                if len(lines) > max_lines:
                    max_lines = len(lines)

            row_h = max(16.0, 7.0 + max_lines * line_h)
            if self.y - row_h < MARGIN_BOTTOM:
                self._start_new_page(is_first=False)
                draw_header_row()

            y_bot = self.y - row_h
            fill = (0.97, 0.98, 0.99) if r_idx % 2 == 1 else (1.0, 1.0, 1.0)
            self._draw_rect(
                MARGIN_X,
                y_bot,
                CONTENT_WIDTH,
                row_h,
                fill_rgb=fill,
                stroke_rgb=(0.84, 0.87, 0.91),
                line_width=0.45,
            )

            cx = MARGIN_X
            for c_idx, lines in enumerate(wrapped_cells):
                w = col_widths[c_idx]
                if c_idx > 0:
                    self._draw_line(cx, y_bot, cx, self.y, rgb=(0.88, 0.90, 0.93), width=0.4)
                ty = self.y - 10.5
                for line in lines:
                    self._draw_text(
                        cx + 4,
                        ty,
                        line,
                        size=font_size,
                        rgb=(0.12, 0.16, 0.23),
                        align=aligns[c_idx],
                        box_width=w - 8,
                    )
                    ty -= line_h
                cx += w

            self.y = y_bot

        self.y -= 12

    def build(self) -> bytes:
        if self.current_cmds:
            self.pages.append(self.current_cmds)
            self.current_cmds = []

        total_pages = len(self.pages)
        # Añadir pie de página numerado a cada página
        finalized_pages: List[bytes] = []
        for idx, cmds in enumerate(self.pages, start=1):
            footer_cmds = list(cmds)
            footer_line = (
                f"q 0.5 w 0.82 0.85 0.90 RG {MARGIN_X:.2f} 28.00 m {MARGIN_X + CONTENT_WIDTH:.2f} 28.00 l S Q"
            ).encode("ascii")
            left_txt = (
                b"BT /F1 7.50 Tf 0.45 0.50 0.58 rg 1 0 0 1 34.00 16.00 Tm ("
                + _to_pdf_bytes_str("Sistema de Gestión de Inventarios y Trazabilidad - Documento de Estudio")
                + b") Tj ET"
            )
            right_label = f"Página {idx} de {total_pages}"
            right_x = PAGE_WIDTH - MARGIN_X - _approx_text_width(right_label, 7.5)
            right_txt = (
                f"BT /F1 7.50 Tf 0.45 0.50 0.58 rg 1 0 0 1 {right_x:.2f} 16.00 Tm (".encode("ascii")
                + _to_pdf_bytes_str(right_label)
                + b") Tj ET"
            )
            footer_cmds.extend([footer_line, left_txt, right_txt])
            finalized_pages.append(b"\n".join(footer_cmds))

        # Construcción de objetos PDF 1.4
        # 1 = Catalog, 2 = Pages, 3 = Font Helvetica, 4 = Font Helvetica-Bold
        # Para cada página i: (5 + 2*i) = Page object, (6 + 2*i) = Compressed content stream
        objects: List[bytes] = []
        page_obj_ids = [5 + 2 * i for i in range(total_pages)]
        kids_str = " ".join(f"{pid} 0 R" for pid in page_obj_ids)

        objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")
        objects.append(f"<< /Type /Pages /Kids [ {kids_str} ] /Count {total_pages} >>".encode("ascii"))
        objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
        objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>")

        for i, stream_raw in enumerate(finalized_pages):
            stream_obj_id = 6 + 2 * i
            compressed = zlib.compress(stream_raw, level=6)
            page_dict = (
                f"<< /Type /Page /Parent 2 0 R "
                f"/MediaBox [0 0 {PAGE_WIDTH:.2f} {PAGE_HEIGHT:.2f}] "
                f"/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> "
                f"/Contents {stream_obj_id} 0 R >>"
            ).encode("ascii")
            stream_obj = (
                f"<< /Length {len(compressed)} /Filter /FlateDecode >>\nstream\n".encode("ascii")
                + compressed
                + b"\nendstream"
            )
            objects.append(page_dict)
            objects.append(stream_obj)

        out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
        offsets: List[int] = [0]
        for obj_num, obj_body in enumerate(objects, start=1):
            offsets.append(len(out))
            out.extend(f"{obj_num} 0 obj\n".encode("ascii"))
            out.extend(obj_body)
            out.extend(b"\nendobj\n")

        xref_offset = len(out)
        out.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
        out.extend(b"0000000000 65535 f \n")
        for off in offsets[1:]:
            out.extend(f"{off:010d} 00000 n \n".encode("ascii"))

        out.extend(
            (
                f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
                f"startxref\n{xref_offset}\n%%EOF\n"
            ).encode("ascii")
        )
        return bytes(out)
