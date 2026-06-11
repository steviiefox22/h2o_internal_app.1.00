from __future__ import annotations

import io
from typing import Iterable, Sequence

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from .utils import logo_path


def build_table_pdf(
    title: str,
    subtitle: str,
    headers: Sequence[str],
    rows: Iterable[Sequence[str]],
    footer: str = "H2O Irrigação",
    landscape_mode: bool = True,
) -> bytes:
    buffer = io.BytesIO()
    pagesize = landscape(A4) if landscape_mode else A4
    doc = SimpleDocTemplate(
        buffer,
        pagesize=pagesize,
        leftMargin=10 * mm,
        rightMargin=10 * mm,
        topMargin=12 * mm,
        bottomMargin=10 * mm,
        title=title,
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "H2OTitle",
        parent=styles["Heading1"],
        fontName="Helvetica-Bold",
        fontSize=18,
        leading=22,
        textColor=colors.HexColor("#093b72"),
        spaceAfter=2,
    )
    subtitle_style = ParagraphStyle(
        "H2OSubtitle",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=9,
        leading=12,
        textColor=colors.HexColor("#5f6f80"),
        spaceAfter=8,
    )
    cell_style = ParagraphStyle(
        "H2OCell",
        parent=styles["BodyText"],
        fontName="Helvetica",
        fontSize=7.5,
        leading=9,
        textColor=colors.black,
    )

    elements = []
    lp = logo_path()
    if lp:
        try:
            elements.append(Image(lp, width=34 * mm, height=14 * mm, kind="proportional"))
        except Exception:
            pass

    elements.append(Paragraph(title, title_style))
    elements.append(Paragraph(subtitle, subtitle_style))

    data = [[Paragraph(f"<b>{h}</b>", cell_style) for h in headers]]
    for row in rows:
        data.append([Paragraph(str(col or "-"), cell_style) for col in row])

    if len(data) == 1:
        data.append([Paragraph("Nenhum registro encontrado.", cell_style)] + [""] * (len(headers) - 1))

    total_width = pagesize[0] - (20 * mm)
    col_width = total_width / max(1, len(headers))
    col_widths = [col_width] * len(headers)

    table = Table(data, colWidths=col_widths, repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0b6fc2")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 7.5),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f7fbff")]),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#dbe7f1")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    elements.append(table)
    elements.append(Spacer(1, 4 * mm))
    elements.append(Paragraph(footer, subtitle_style))

    doc.build(elements)
    return buffer.getvalue()
