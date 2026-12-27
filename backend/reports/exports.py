"""CSV and PDF files from a report's rows."""

import csv
import io
from pathlib import Path

import reportlab
from django.utils import formats, timezone
from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

NUMERIC = ("money", "number", "percent")


def words(key):
    text = str(key).replace("_", " ")
    return text[:1].upper() + text[1:]


def show(value, kind, currency=""):
    """A value as text for people."""
    if value is None or value == "":
        return "–"
    if kind == "money":
        return f"{currency} {value:,.2f}".strip()
    if kind == "number":
        return f"{value:,}"
    if kind == "percent":
        return f"{value:g}%"
    if kind == "status":
        return words(value)
    if kind in ("date", "datetime"):
        if hasattr(value, "hour"):
            value = timezone.localtime(value)
        return formats.date_format(value, "M j, Y, g:i A" if kind == "datetime" else "M j, Y")
    return str(value)


def _cell(value, kind):
    """A value for a spreadsheet: plain numbers and ISO dates."""
    if value is None:
        return ""
    if kind in ("date", "datetime"):
        if hasattr(value, "hour"):
            value = timezone.localtime(value)
            return value.strftime("%Y-%m-%d %H:%M" if kind == "datetime" else "%Y-%m-%d")
        return value.isoformat()
    if kind == "status":
        return words(value)
    if kind == "text":
        # A name such as =HYPERLINK(...) must not run as a formula when the file is opened
        text = str(value)
        return f"'{text}" if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text
    return value


def to_csv(report, rows):
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow([label for _, label, _ in report.columns])
    for row in rows:
        writer.writerow([_cell(row[key], kind) for key, _, kind in report.columns])
    return ("\ufeff" + buffer.getvalue()).encode()  # the mark tells Excel that this is UTF-8


INK, SOFT = colors.HexColor("#2F2622"), colors.HexColor("#6A5A50")
MOCHA, BEIGE, LINE = colors.HexColor("#A48374"), colors.HexColor("#EBE2DB"), colors.HexColor("#DCD1C6")
_fonts = Path(reportlab.__file__).parent / "fonts"
pdfmetrics.registerFont(TTFont("Body", _fonts / "Vera.ttf"))
pdfmetrics.registerFont(TTFont("Body-Bold", _fonts / "VeraBd.ttf"))
_text = ParagraphStyle("text", fontName="Body", fontSize=7, leading=9.5, textColor=INK)
_right = ParagraphStyle("right", _text, alignment=TA_RIGHT)
_head = ParagraphStyle("head", _text, fontName="Body-Bold")
_head_right = ParagraphStyle("head_right", _head, alignment=TA_RIGHT)
WIDTHS = {"text": 3, "money": 2.1, "number": 1.3, "percent": 1.5, "date": 1.9, "datetime": 2.8, "status": 2}


def _p(text, style):
    return Paragraph(str(text).replace("&", "&amp;").replace("<", "&lt;"), style)


def to_pdf(report, rows, summary, note, lines, store, currency, author):
    buffer = io.BytesIO()
    document = SimpleDocTemplate(
        buffer,
        pagesize=landscape(A4),
        leftMargin=14 * mm,
        rightMargin=14 * mm,
        topMargin=14 * mm,
        bottomMargin=16 * mm,
        title=f"{report.title} report",
        author=store,
    )
    printed = f"Generated {show(timezone.now(), 'datetime')} by {author}"

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont("Body", 7)
        canvas.setFillColor(SOFT)
        canvas.drawString(14 * mm, 9 * mm, printed)
        canvas.drawRightString(landscape(A4)[0] - 14 * mm, 9 * mm, f"Page {doc.page}")
        canvas.restoreState()

    story = [
        _p(store, ParagraphStyle("store", _text, textColor=SOFT, fontSize=9, leading=13)),
        _p(f"{report.title} report", ParagraphStyle("title", _head, fontSize=17, leading=24)),
        *[_p(line, ParagraphStyle("line", _text, fontSize=8, leading=12, textColor=SOFT)) for line in lines],
        Spacer(0, 5 * mm),
    ]
    tiles = Table(
        [
            [_p(label, ParagraphStyle("tile", _text, textColor=SOFT)) for label, _, _ in summary],
            [_p(show(v, kind, currency), ParagraphStyle("value", _head, fontSize=11, leading=15)) for _, v, kind in summary],
        ],
        colWidths=[document.width / len(summary)] * len(summary),
    )
    tiles.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), BEIGE),
                ("TOPPADDING", (0, 0), (-1, 0), 7),
                ("BOTTOMPADDING", (0, 1), (-1, 1), 8),
                ("LEFTPADDING", (0, 0), (-1, -1), 9),
            ]
        )
    )
    story += [tiles, Spacer(0, 5 * mm)]
    widths = [WIDTHS[kind] for _, _, kind in report.columns]
    body = [[_p(label, _head_right if kind in NUMERIC else _head) for _, label, kind in report.columns]]
    body += [
        [_p(show(row[key], kind, "" if kind == "money" else currency), _right if kind in NUMERIC else _text) for key, _, kind in report.columns]
        for row in rows
    ]
    table = Table(body, colWidths=[document.width * w / sum(widths) for w in widths], repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("LINEBELOW", (0, 0), (-1, 0), 1, MOCHA),
                ("LINEBELOW", (0, 1), (-1, -1), 0.4, LINE),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ("LEFTPADDING", (0, 0), (-1, -1), 3),
                ("RIGHTPADDING", (0, 0), (-1, -1), 3),
            ]
        )
    )
    story.append(table if rows else _p("No records match these filters.", _text))
    if any(kind == "money" for _, _, kind in report.columns):
        note = f"{note} Amounts are in {currency}.".strip()
    if note:
        story += [Spacer(0, 4 * mm), _p(note, ParagraphStyle("note", _text, textColor=SOFT))]
    document.build(story, onFirstPage=footer, onLaterPages=footer)
    return buffer.getvalue()
