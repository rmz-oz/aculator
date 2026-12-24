"""One term's PO results as PDF and Excel for the head of department (#36).

Both formats show department.term_matrix(): courses down, POs across, the
department mean at the bottom, then each PO with its planned action.
"""

from io import BytesIO
from xml.sax.saxutils import escape

from django.conf import settings
from django.utils.formats import number_format
from django.utils.translation import gettext as _
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Table, TableStyle

INK = "0D1117"
MUTED = "5F646C"
RED = "C21F32"
BAND = "F4F5F7"
REGULAR, BOLD = "SchibstedGrotesk", "SchibstedGrotesk-Bold"


def _title(matrix):
    return _("Program outcomes, %(term)s") % {"term": matrix["term"]}


def _note(matrix):
    return _(
        "Mean score of each course per program outcome, out of 100. The department mean counts every course once. "
        "Red is below %(target)s. An empty cell: the course does not measure the outcome, "
        "or fewer than five students have a score."
    ) % {"target": matrix["target"]}


def _fonts():
    """Helvetica has no ş, ğ or ı, so the PDF embeds the app's own typeface."""
    if REGULAR not in pdfmetrics.getRegisteredFontNames():
        folder = settings.BASE_DIR / "report" / "fonts"
        pdfmetrics.registerFont(TTFont(REGULAR, str(folder / "SchibstedGrotesk-Regular.ttf")))
        pdfmetrics.registerFont(TTFont(BOLD, str(folder / "SchibstedGrotesk-Bold.ttf")))
        pdfmetrics.registerFontFamily(REGULAR, normal=REGULAR, bold=BOLD, italic=REGULAR, boldItalic=BOLD)


def _footer(canvas, doc):
    canvas.setFont(REGULAR, 8)
    canvas.setFillColor(colors.HexColor(f"#{MUTED}"))
    canvas.drawString(doc.leftMargin, 9 * mm, "aculator")
    canvas.drawRightString(doc.pagesize[0] - doc.rightMargin, 9 * mm, str(canvas.getPageNumber()))


def term_matrix_pdf(matrix):
    """An A4 landscape PDF; returns bytes."""
    _fonts()
    ink, muted, red, band = (colors.HexColor(f"#{c}") for c in (INK, MUTED, RED, BAND))
    title = ParagraphStyle("title", fontName=BOLD, fontSize=20, leading=24, textColor=ink)
    heading = ParagraphStyle("heading", fontName=BOLD, fontSize=13, leading=17, textColor=ink, spaceBefore=20, spaceAfter=6)
    note = ParagraphStyle("note", fontName=REGULAR, fontSize=9, leading=13, textColor=muted, spaceBefore=4, spaceAfter=12)
    text = ParagraphStyle("text", fontName=REGULAR, fontSize=9, leading=12, textColor=ink)

    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=landscape(A4), title=_title(matrix), author="aculator",
        leftMargin=16 * mm, rightMargin=16 * mm, topMargin=15 * mm, bottomMargin=17 * mm,
    )
    base = [
        ("FONT", (0, 0), (-1, -1), REGULAR, 9),
        ("FONT", (0, 0), (-1, 0), BOLD, 9),
        ("TEXTCOLOR", (0, 0), (-1, -1), ink),
        ("TEXTCOLOR", (0, 0), (-1, 0), muted),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [band, colors.white]),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]

    lines = [(row["offering"].course.code, row["scores"]) for row in matrix["courses"]]
    lines.append((_("Department mean"), matrix["department_means"]))
    style = base + [("ALIGN", (1, 0), (-1, -1), "RIGHT"), ("FONT", (0, -1), (-1, -1), BOLD, 9)]
    for r, (_name, scores) in enumerate(lines, start=1):
        for c, score in enumerate(scores, start=1):
            if score is not None and score < matrix["target"]:
                style.append(("TEXTCOLOR", (c, r), (c, r), red))
    first = 42 * mm
    scores_table = Table(
        [[_("Course"), *(po.code for po in matrix["pos"])]]
        + [[name, *("" if s is None else number_format(s, 1) for s in scores)] for name, scores in lines],
        colWidths=[first] + [(doc.width - first) / max(len(matrix["pos"]), 1)] * len(matrix["pos"]),
        repeatRows=1, style=TableStyle(style),
    )

    outcomes = [[_("PO"), _("Description"), _("Planned action")]]
    for po in matrix["pos"]:
        outcomes.append([
            po.code,
            Paragraph(escape(po.description), text),
            Paragraph(escape(matrix["actions"].get(po.pk, "")).replace("\n", "<br/>"), text),
        ])
    outcomes_table = Table(
        outcomes, colWidths=[18 * mm, (doc.width - 18 * mm) * 0.55, (doc.width - 18 * mm) * 0.45],
        repeatRows=1, style=TableStyle(base + [("VALIGN", (0, 0), (-1, -1), "TOP")]),
    )
    doc.build(
        [
            Paragraph(escape(_title(matrix)), title), Paragraph(escape(_note(matrix)), note), scores_table,
            KeepTogether([Paragraph(_("Outcomes and planned actions"), heading), outcomes_table]),
        ],
        onFirstPage=_footer, onLaterPages=_footer,
    )
    return buffer.getvalue()


def _text(sheet, row, column, value):
    """Write text as text: a description starting with = must not become a formula."""
    cell = sheet.cell(row=row, column=column, value=value)
    if cell.data_type == "f":
        cell.data_type = "s"
    return cell


def term_matrix_xlsx(matrix):
    """An .xlsx workbook with numeric cells, so the reader can calculate; returns bytes."""
    head, bold = Font(bold=True, color=MUTED), Font(bold=True, color=INK)
    book = Workbook()
    sheet = book.active
    sheet.title = _("Scores")
    sheet["A1"], sheet["A2"] = _title(matrix), _note(matrix)
    sheet["A1"].font = Font(bold=True, size=16, color=INK)
    sheet["A2"].font = Font(color=MUTED)

    top = 4
    for c, name in enumerate([_("Course"), *(po.code for po in matrix["pos"])], start=1):
        cell = _text(sheet, top, c, name)
        cell.font, cell.alignment = head, Alignment(horizontal="left" if c == 1 else "right")
    lines = [(row["offering"].course.code, row["scores"]) for row in matrix["courses"]]
    lines.append((_("Department mean"), matrix["department_means"]))
    for r, (name, scores) in enumerate(lines, start=top + 1):
        last = r == top + len(lines)
        _text(sheet, r, 1, name).font = bold if last else Font(color=INK)
        for c, score in enumerate(scores, start=2):
            if score is None:
                continue
            cell = sheet.cell(row=r, column=c, value=float(score))
            cell.number_format = "0.0"
            below = score < matrix["target"]
            cell.font = Font(bold=last, color=RED if below else INK)
            if below:
                cell.fill = PatternFill("solid", fgColor="FBE4E7")
    sheet.column_dimensions["A"].width = 22
    for c in range(2, len(matrix["pos"]) + 2):
        sheet.column_dimensions[get_column_letter(c)].width = 9
    sheet.freeze_panes = sheet.cell(row=top + 1, column=2)
    sheet.page_setup.orientation, sheet.page_setup.paperSize = "landscape", sheet.PAPERSIZE_A4
    sheet.page_setup.fitToHeight = 0
    sheet.sheet_properties.pageSetUpPr.fitToPage = True

    notes = book.create_sheet(_("Planned actions"))
    for c, (name, width) in enumerate([(_("PO"), 8), (_("Description"), 70), (_("Planned action"), 60)], start=1):
        _text(notes, 1, c, name).font = head
        notes.column_dimensions[get_column_letter(c)].width = width
    for r, po in enumerate(matrix["pos"], start=2):
        for c, value in enumerate([po.code, po.description, matrix["actions"].get(po.pk, "")], start=1):
            _text(notes, r, c, value).alignment = Alignment(wrap_text=True, vertical="top")
    notes.freeze_panes = "A2"

    buffer = BytesIO()
    book.save(buffer)
    return buffer.getvalue()
