"""A course's mark sheet as an Excel file that keeps calculating.

The layout is the faculty's own LO-PO template: LOs against questions, points per question, students
below. Two things are new: the relation tables are written once, and the second sheet turns the marks
into LO and PO scores with formulas, so a mark typed in Excel or Google Sheets moves them at once.
"""


from django.utils.translation import gettext as _
from openpyxl import Workbook
from openpyxl.formatting.rule import CellIsRule
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter as col
from openpyxl.worksheet.datavalidation import DataValidation

from .formulas import saved
from .models import AssessmentLOWeight, Grade, LOPOWeight, ScanSheet
from .ring import _outcomes
from .target import po_target

BLUE, TYPED, INK, RED = "1D4ED8", "E3EBFD", "0D1117", "C21F32"
SPARE = 20  # empty rows for students added later
FIRST = 6  # row of the first student on the first two sheets


def _put(sheet, cell, value, bold=False, fill=None, color=INK, left=False, wrap=False, size=11, form=None):
    c = sheet[cell]
    c.value = value
    if isinstance(value, str) and form != "formula":
        c.data_type = "s"  # names come from files and photos: a leading "=" must stay text
    c.font = Font(name="Arial", size=size, bold=bold, color=color)
    if fill:
        c.fill = PatternFill("solid", fgColor=fill)
    c.alignment = Alignment(horizontal="left" if left else "center", vertical="center", wrap_text=wrap)
    if form and form != "formula":
        c.number_format = form
    return c


def _calc(sheet, cell, formula, form="0.0", **look):
    c = _put(sheet, cell, formula, form="formula", **look)
    c.number_format = form
    return c


def _head(sheet, cell, value, **look):
    return _put(sheet, cell, value, bold=True, fill=BLUE, color="FFFFFF", **look)


def _sheet(book, title, heading):
    sheet = book.create_sheet(title[:31].translate(str.maketrans(dict.fromkeys("[]:*?/\\'", " "))))
    sheet.sheet_view.showGridLines = False
    _put(sheet, "A1", heading, bold=True, left=True, size=16)
    sheet.row_dimensions[1].height = 28
    sheet.page_setup.orientation, sheet.page_setup.fitToHeight = "landscape", 0
    sheet.sheet_properties.pageSetUpPr.fitToPage = True
    return sheet


def _ref(sheet):
    return "'" + sheet.title.replace("'", "''") + "'!"


def _people(offering, exams):
    """[(number, name, {assessment id: marks per column})]: papers read with the phone first, then the class."""
    seats = {seat.student.username: seat for seat in offering.enrollments.select_related("student").order_by("student__last_name", "student__first_name", "pk")}
    marks = {}
    for grade in Grade.objects.filter(enrollment__offering=offering).select_related("assessment"):
        marks.setdefault(grade.enrollment_id, {})[grade.assessment_id] = float(grade.score)
    papers = {}
    for exam in exams:
        n = len(exam.questions)
        for paper in ScanSheet.objects.filter(session__assessment=exam).order_by("updated_at"):
            if len(paper.scores) == n:
                papers.setdefault((paper.student_number, paper.name), {})[exam.pk] = paper.scores
    rows = []
    for (number, name), read in papers.items():
        seat = seats.pop(number, None)
        rows.append((number, name or (seat.student.get_full_name() if seat else ""), {**(marks.get(seat.pk, {}) if seat else {}), **read}))
    return rows + [(number, seat.student.get_full_name(), marks.get(seat.pk, {})) for number, seat in seats.items()]


def workbook(offering):
    """The bytes of the .xlsx file."""
    code = f"{offering.course.code[:3]} {offering.course.code[3:]}"
    los = list(offering.learning_outcomes.all())
    work = sorted(offering.assessments.filter(replaces=None), key=lambda a: (a.held_on is None, str(a.held_on or ""), a.name))
    exams = [a for a in work if a.questions]
    weights = {(w.assessment_id, w.learning_outcome_id): float(w.weight) for w in AssessmentLOWeight.objects.filter(assessment__in=work)}
    people = _people(offering, exams)
    rows = len(people) + SPARE

    book = Workbook()
    book.remove(book.active)
    marks = _sheet(book, _("Marks"), f"{code} {offering.course.name}, {offering.term}")
    result = _sheet(book, _("LO and PO"), _("%(course)s, LO and PO scores out of 100") % {"course": code})
    matrix = _sheet(book, _("PO x LO"), _("%(course)s, how much each LO serves each PO (0 to 5)") % {"course": code})

    # Where each assessment's marks are: (sheet, first column, last column, first student's row, row of the points, row of the first LO).
    place = {}
    top = 16 if len(los) < 8 else len(los) + 8
    for exam in exams:
        sheet = _sheet(book, exam.name, f"{code}, {exam.name}")
        n = len(exam.questions)
        _put(sheet, "B3", _("Topic"), bold=True)
        sheet.row_dimensions[3].height = 62
        _head(sheet, "B4", _("LO x QUESTION"))
        points, last = 6 + len(los), col(2 + n)
        for q, part in enumerate(exam.questions):
            c = col(3 + q)
            _put(sheet, f"{c}3", part.get("topic", ""), wrap=True, size=10)
            _head(sheet, f"{c}4", part["name"])
            for j, lo in enumerate(los):
                _put(sheet, f"{c}{5 + j}", part.get("los", {}).get(lo.code, 0), fill=TYPED)
            _put(sheet, f"{c}{points}", part["max"], bold=True, fill=TYPED)
            _head(sheet, f"{c}{top - 1}", part["name"])
            sheet.column_dimensions[c].width = 15
            check = DataValidation(type="decimal", operator="between", formula1="0", formula2=f"{c}${points}", showErrorMessage=True,
                                   error=_("More points than the question has."))
            sheet.add_data_validation(check)
            check.add(f"{c}{top}:{c}{top + rows - 1}")
        for j, lo in enumerate(los):
            _put(sheet, f"B{5 + j}", lo.code, bold=True)
        _put(sheet, f"B{points}", _("Points"), bold=True)
        total = col(3 + n)
        _head(sheet, f"{total}4", _("Total"))
        _calc(sheet, f"{total}{points}", f"=SUM(C{points}:{last}{points})", form="0", bold=True)
        _head(sheet, f"{total}{top - 1}", _("Total"))
        _names(sheet, marks, top, rows)
        for r, (_number, _name, own) in enumerate(people):
            given = own.get(exam.pk)
            for q, value in enumerate(given if isinstance(given, list) else ()):
                _put(sheet, f"{col(3 + q)}{top + r}", value, fill=TYPED)
        for r in range(rows):
            y = top + r
            for q in range(n):
                _put(sheet, f"{col(3 + q)}{y}", sheet[f"{col(3 + q)}{y}"].value, fill=TYPED)
            _calc(sheet, f"{total}{y}", f'=IF(COUNT(C{y}:{last}{y})=0,"",SUM(C{y}:{last}{y})/{total}${points}*100)', bold=True)
        place[exam.pk] = (sheet, "C", last, top, points, 5, total)

    # Notes sheet: one column per assessment, exams with parts by formula.
    _put(marks, "A2", _("Fill in the blue cells; the rest is calculated."), left=True)
    _put(marks, "B3", _("Points"), bold=True)
    _put(marks, "B4", _("Share of the grade (%)"), bold=True)
    for c, text in (("A", _("Student number")), ("B", _("Name"))):
        _head(marks, f"{c}5", text)
    at = {}
    for i, a in enumerate(work):
        c = at[a.pk] = col(3 + i)
        _head(marks, f"{c}5", a.name, wrap=True)
        _put(marks, f"{c}3", 100 if a.questions else float(a.max_score), fill=None if a.questions else TYPED)
        _put(marks, f"{c}4", float(a.percent) if a.percent is not None else None, bold=True, fill=TYPED)
        marks.column_dimensions[c].width = 14
    first, last = col(3), col(2 + max(1, len(work)))
    mean = col(3 + max(1, len(work)))
    _head(marks, f"{mean}5", _("Mean so far"), wrap=True)
    _calc(marks, f"{mean}4", f"=SUM({first}4:{last}4)", form="0.##", bold=True)
    marks.column_dimensions[mean].width = 14
    for r in range(rows):
        y = FIRST + r
        number, name, own = people[r] if r < len(people) else (None, None, {})
        _put(marks, f"A{y}", number, fill=TYPED, form="@")
        _put(marks, f"B{y}", name, fill=TYPED, left=True)
        for a in work:
            c = at[a.pk]
            if a.questions:
                sheet, _a, _b, start, _p, _l, total = place[a.pk]
                # A mark entered as a total only, without its parts, is written as it is.
                given = own.get(a.pk)
                if isinstance(given, float):
                    _put(marks, f"{c}{y}", given / float(a.max_score) * 100, form="0.0")
                else:
                    _calc(marks, f"{c}{y}", f"={_ref(sheet)}{total}{start + r}")
            else:
                _put(marks, f"{c}{y}", own.get(a.pk), fill=TYPED)
        # Without array functions, so that Excel, Google Sheets and Numbers agree.
        up = "+".join(f'IF({at[a.pk]}{y}="",0,{at[a.pk]}$4*{at[a.pk]}{y}/{at[a.pk]}$3)' for a in work) or "0"
        down = "+".join(f'IF({at[a.pk]}{y}="",0,{at[a.pk]}$4)' for a in work) or "0"
        _calc(marks, f"{mean}{y}", f'=IF(({down})=0,"",({up})/({down})*100)', bold=True)
    marks.column_dimensions["A"].width, marks.column_dimensions["B"].width = 20, 24
    marks.freeze_panes = f"C{FIRST}"

    # PO x LO, and which assessment measures which LO.
    levels = {}
    for w in LOPOWeight.objects.filter(learning_outcome__offering=offering).select_related("component__program_outcome"):
        levels.setdefault((w.component.program_outcome.code, w.learning_outcome_id), []).append(w.weight)
    pos = _outcomes()
    _head(matrix, "A3", _("PO x LO"))
    _head(matrix, "B3", _("Program outcome"))
    for j, lo in enumerate(los):
        _head(matrix, f"{col(3 + j)}3", lo.code)
    for i, (po, name) in enumerate(pos):
        _put(matrix, f"A{4 + i}", po, bold=True)
        _put(matrix, f"B{4 + i}", name, left=True)
        for j, lo in enumerate(los):
            found = levels.get((po, lo.pk), [])
            _put(matrix, f"{col(3 + j)}{4 + i}", round(sum(found) / len(found), 2) if found else 0, fill=TYPED)
    row = 6 + len(pos)
    _put(matrix, f"A{row}", _("How much each piece of work counts in each LO"), bold=True, left=True)
    measure = row + 2
    _head(matrix, f"B{row + 1}", _("Work"))
    for j, lo in enumerate(los):
        _head(matrix, f"{col(3 + j)}{row + 1}", lo.code)
    for i, a in enumerate(work):
        _put(matrix, f"B{measure + i}", a.name, left=True)
        for j, lo in enumerate(los):
            _put(matrix, f"{col(3 + j)}{measure + i}", weights.get((a.pk, lo.pk), 0), fill=TYPED, form="0.00")
    row = measure + len(work) + 1
    for j, lo in enumerate(los):
        _put(matrix, f"A{row + j}", lo.code, bold=True)
        _put(matrix, f"B{row + j}", lo.description, left=True)
    matrix.column_dimensions["A"].width, matrix.column_dimensions["B"].width = 12, 28

    # LO and PO.
    m, x = _ref(marks), _ref(matrix)
    _put(result, "A2", _("Target"), bold=True, left=True)
    _put(result, "B2", float(po_target()), bold=True, fill=TYPED, form="0")
    _put(result, "B3", _("Class mean"), bold=True)
    _put(result, "B4", _("At the target (%)"), bold=True)
    _head(result, "A5", _("Student number"))
    _head(result, "B5", _("Name"))
    end = FIRST + rows - 1
    heads = [lo.code for lo in los] + [po for po, _name in pos]
    for i, text in enumerate(heads):
        c = col(3 + i)
        _head(result, f"{c}5", text)
        span = f"{c}{FIRST}:{c}{end}"
        _calc(result, f"{c}3", f'=IF(COUNT({span})=0,"",AVERAGE({span}))', bold=True)
        _calc(result, f"{c}4", f'=IF(COUNT({span})=0,"",COUNTIF({span},">="&$B$2)/COUNT({span})*100)', form="0")
    for r in range(rows):
        y = FIRST + r
        _calc(result, f"A{y}", f'=IF({m}A{y}="","",{m}A{y})', form="@")
        _calc(result, f"B{y}", f'=IF({m}B{y}="","",{m}B{y})', form="@", left=True)
        for j in range(len(los)):
            up, down = [], []
            for i, a in enumerate(work):
                weight, cell = f"{x}${col(3 + j)}${measure + i}", f"{m}${at[a.pk]}{y}"
                share = f"{cell}/{m}${at[a.pk]}$3"
                if a.questions:
                    sheet, c0, c1, start, points, lo_row, _total = place[a.pk]
                    s = _ref(sheet)
                    level, got, most = (f"{s}${c0}${lo_row + j}:${c1}${lo_row + j}", f"{s}${c0}{start + r}:${c1}{start + r}", f"{s}${c0}${points}:${c1}${points}")
                    # By the parts when they are there, else by the total.
                    share = f'IF(OR(COUNT({got})=0,SUMPRODUCT({level},{most})=0),{share},SUMPRODUCT({level},{got})/SUMPRODUCT({level},{most}))'
                up.append(f'IF({cell}="",0,{weight}*{share})')
                down.append(f'IF({cell}="",0,{weight})')
            if work:
                _calc(result, f"{col(3 + j)}{y}", f'=IF(({"+".join(down)})=0,"",({"+".join(up)})/({"+".join(down)})*100)')
        for i in range(len(pos)):
            up = "+".join(f'IF(${col(3 + j)}{y}="",0,{x}${col(3 + j)}${4 + i}*${col(3 + j)}{y})' for j in range(len(los))) or "0"
            down = "+".join(f'IF(${col(3 + j)}{y}="",0,{x}${col(3 + j)}${4 + i})' for j in range(len(los))) or "0"
            _calc(result, f"{col(3 + len(los) + i)}{y}", f'=IF(({down})=0,"",({up})/({down}))')
    red = Font(color=RED)
    if heads:
        wide = col(2 + len(heads))
        # A blank text cell is not below anything, so the rule looks at numbers only.
        result.conditional_formatting.add(f"C3:{wide}3", CellIsRule(operator="between", formula=["0", "$B$2-0.0001"], font=red))
        result.conditional_formatting.add(f"C{FIRST}:{wide}{end}", CellIsRule(operator="between", formula=["0", "$B$2-0.0001"], font=red))
    result.column_dimensions["A"].width, result.column_dimensions["B"].width = 20, 24
    result.freeze_panes = f"C{FIRST}"

    return saved(book)


def _names(sheet, marks, top, rows):
    _head(sheet, f"A{top - 1}", _("Student number"))
    _head(sheet, f"B{top - 1}", _("Name"))
    m = _ref(marks)
    for r in range(rows):
        _calc(sheet, f"A{top + r}", f'=IF({m}A{FIRST + r}="","",{m}A{FIRST + r})', form="@")
        _calc(sheet, f"B{top + r}", f'=IF({m}B{FIRST + r}="","",{m}B{FIRST + r})', form="@", left=True)
    sheet.column_dimensions["A"].width, sheet.column_dimensions["B"].width = 20, 24
    sheet.freeze_panes = f"C{top}"
