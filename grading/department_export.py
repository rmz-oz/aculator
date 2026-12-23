"""PDF and Excel export of one term's PO results, for the head of department (#36).

Guidelines p. 10 give this as an example of a useful feature: the numbers of
department.term_matrix(), laid out like the tables in a MÜDEK self evaluation
report, in the two formats a reviewer actually asks for.
"""

from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.pagesizes import landscape, letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from aculator_engine import display

INK = colors.HexColor("#0D1117")
MUTED = colors.HexColor("#5F646C")
RED = colors.HexColor("#C21F32")
LINE = colors.HexColor("#E5E7EA")
RED_FILL = "FBE4E7"


def _cell(value):
    return display(value, "1") if value is not None else "\u2014"  # em dash


def _below(value, target):
    return value is not None and value < target


def term_matrix_pdf(matrix):
    """Render department.term_matrix()'s data as a landscape PDF; returns bytes."""
    buf = BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=landscape(letter),
        leftMargin=0.6 * inch, rightMargin=0.6 * inch, topMargin=0.6 * inch, bottomMargin=0.6 * inch,
    )
    styles = getSampleStyleSheet()
    title_style = styles["Title"]
    title_style.textColor = INK
    muted_style = styles["Normal"]
    muted_style.textColor = MUTED

    header = ["Course"] + [po.code for po in matrix["pos"]]
    rows = [header]
    for row in matrix["courses"]:
        offering = row["offering"]
        rows.append([f"{offering.course.code}"] + [_cell(v) for v in row["scores"]])
    rows.append(["Department mean"] + [_cell(v) for v in matrix["department_means"]])

    table = Table(rows, repeatRows=1)
    style = [
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("FONT", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONT", (0, -1), (0, -1), "Helvetica-Bold"),
        ("TEXTCOLOR", (0, 0), (-1, 0), MUTED),
        ("TEXTCOLOR", (0, 0), (0, -1), INK),
        ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
        ("LINEBELOW", (0, 0), (-1, 0), 0.75, LINE),
        ("LINEABOVE", (0, -1), (-1, -1), 0.75, LINE),
        ("ROWBACKGROUNDS", (0, 1), (-1, -2), [colors.white, colors.HexColor("#F5F6F7")]),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]
    for r, row in enumerate(matrix["courses"], start=1):
        for c, value in enumerate(row["scores"], start=1):
            if _below(value, matrix["target"]):
                style.append(("TEXTCOLOR", (c, r), (c, r), RED))
    for c, value in enumerate(matrix["department_means"], start=1):
        if _below(value, matrix["target"]):
            style.append(("TEXTCOLOR", (c, -1), (c, -1), RED))
    table.setStyle(TableStyle(style))

    story = [
        Paragraph(f"Program outcomes, {matrix['term']}", title_style),
        Spacer(1, 4),
        Paragraph(
            f"Each course's mean per program outcome, and the department mean along the bottom. "
            f"Red is below {display(matrix['target'], '1')}.",
            muted_style,
        ),
        Spacer(1, 14),
        table,
    ]
    doc.build(story)
    return buf.getvalue()


def term_matrix_xlsx(matrix):
    """Render department.term_matrix()'s data as an .xlsx workbook; returns bytes."""
    wb = Workbook()
    ws = wb.active
    ws.title = str(matrix["term"])[:31]  # sheet names cap at 31 chars

    header_font = Font(bold=True, color="5F646C")
    bold = Font(bold=True)
    red_font = Font(color="C21F32")
    red_fill = PatternFill("solid", fgColor=RED_FILL)
    right = Alignment(horizontal="right")

    header = ["Course"] + [po.code for po in matrix["pos"]]
    ws.append(header)
    for cell in ws[1]:
        cell.font = header_font

    for row in matrix["courses"]:
        offering = row["offering"]
        ws.append([offering.course.code] + [_cell(v) for v in row["scores"]])
        r = ws.max_row
        for c, value in enumerate(row["scores"], start=2):
            cell = ws.cell(row=r, column=c)
            cell.alignment = right
            if _below(value, matrix["target"]):
                cell.font, cell.fill = red_font, red_fill

    ws.append(["Department mean"] + [_cell(v) for v in matrix["department_means"]])
    r = ws.max_row
    ws.cell(row=r, column=1).font = bold
    for c, value in enumerate(matrix["department_means"], start=2):
        cell = ws.cell(row=r, column=c)
        cell.alignment, cell.font = right, bold
        if _below(value, matrix["target"]):
            cell.font, cell.fill = Font(bold=True, color="C21F32"), red_fill

    ws.column_dimensions[get_column_letter(1)].width = 18
    for c in range(2, len(header) + 1):
        ws.column_dimensions[get_column_letter(c)].width = 8
    ws.freeze_panes = "B2"

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()
