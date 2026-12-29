"""The Excel files that say which question measures which outcome, and hold the marks.

`write` makes ours: a sheet per exam with the questions across and the students down, and PO x LO beside them, with
levels from 0 to 5. `read` finds the exams again in ours and in the faculty's own contribution form for the
accreditation, which has the students across. `links` takes only the levels, also from a plain table of them.
"""

import re
import textwrap

from django.utils.translation import gettext as _
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter as col
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.worksheet.properties import PageSetupProperties

from .class_list import DAMAGED, open_workbook
from .formulas import saved

ROWS, COLUMNS, TABS = 200, 420, 20
FOLD = str.maketrans("çğıöşüâîÇĞİIÖŞÜ", "cgiosuaicgiiosu")
ABSENT = {"devamsiz", "g", "girmedi", "sinavagirmedi", "absent", "didnotsit", "ng"}
LEFT = {"dersialmadi", "dersibirakti", "withdrew", "notenrolled", "w"}
TYPED = PatternFill("solid", fgColor="E3EBFD")
HEAD = PatternFill("solid", fgColor="1D4ED8")
SPARE = 40  # empty rows for students
FIRST_QUESTION = 4  # its column; the number, the first and the last name stand before it


def key(value):
    """A label without spaces, case, accents or a trailing colon."""
    return re.sub(r"[\s:._-]+", "", str(value if value is not None else "").translate(FOLD).lower())


def number(value):
    """A mark or a level: 12, 12.5, "12,5"; None for anything that is not a number."""
    if isinstance(value, bool) or value is None:
        return None
    if not isinstance(value, int | float):
        text = str(value).strip().replace(",", ".")
        if not re.fullmatch(r"-?\d{1,6}(\.\d+)?", text):
            return None
        value = float(text)
    value = float(value)
    if not abs(value) <= 1e6:  # also leaves out nan
        return None
    return int(value) if value.is_integer() else round(value, 2)


def text(value):
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return " ".join(str(value if value is not None else "").split())[:150]


def _code(value, letters):
    """The number in "ÖÇ3" or "LO 3", or None."""
    found = re.fullmatch(rf"(?:{letters})(\d{{1,2}})", key(value))
    return int(found[1]) if found else None


def _level(value):
    found = number(value)
    return max(0, min(5, round(found))) if found is not None else 0


# Writing

THIN = Side(style="thin", color="C9D1DC")
GRID = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
FONT, LINE = "Arial", 15  # Arial is on every computer and in Google Sheets; LINE is the height of one line of text


def put(sheet, r, c, value, bold=False, typed=False, center=True, head=False, form=None, wrap=False):
    """One cell, with the same thin line around it everywhere. typed: a cell to fill in."""
    cell = sheet.cell(r, c, value)
    if isinstance(value, str) and not form:
        cell.data_type = "s"  # names come from files and photos: a leading "=" must stay text
    cell.font = Font(name=FONT, size=10, bold=bold or head, color="FFFFFF" if head else "0D1117")
    cell.alignment = Alignment(horizontal="center" if center else "left", vertical="center", wrap_text=wrap or head, indent=0 if center else 1)
    cell.border = GRID
    if typed or head:
        cell.fill = HEAD if head else TYPED
    if form:
        cell.number_format = form
    return cell


def new_sheet(book, title, heading):
    sheet = book.create_sheet(_tab(book, title))
    sheet.sheet_view.showGridLines = False
    sheet.sheet_format.defaultRowHeight, sheet.sheet_format.customHeight = 18, True
    top = put(sheet, 1, 1, heading, center=False)
    top.font, top.border = Font(name=FONT, size=15, bold=True, color="0D1117"), Border()
    sheet.row_dimensions[1].height = 30
    sheet.page_setup.orientation = "landscape"
    sheet.sheet_properties.pageSetUpPr = PageSetupProperties(fitToPage=True)
    return sheet


def lines(value, width):
    """How many lines a text takes in a column of this width, counted a little wide so that no program cuts it."""
    return max(1, len(textwrap.wrap(str(value or ""), max(4, int(width * 0.85)))))


def tall(sheet, r, least=18):
    """The row as high as its longest text needs: not every program does this by itself."""
    need = max((lines(c.value, sheet.column_dimensions[c.column_letter].width) for c in sheet[r] if isinstance(c.value, str) and c.alignment.wrap_text), default=1)
    sheet.row_dimensions[r].height = max(least, need * LINE + 5)


def wide(texts, least, most=44):
    """A column's width for the longest of these texts."""
    return max(least, min(most, max((len(str(t or "")) for t in texts), default=0) * 1.2 + 3))


def write(course_code, course_name, los, pos, matrix, exams, people=(), front=None):
    """The bytes of the workbook: a sheet per exam, then PO x LO, then the results.

    On an exam's sheet the questions are columns: how much each serves each LO, its points, and below them one row per
    student; then what every LO and PO says and how the scores come about. pos: codes, or (code, text).
    exams: [{"name", "percent", "questions"}]; people: [(number, name, {exam index: marks or None})].
    front(book, places) may add to the workbook before it is saved.
    """
    book = Workbook()
    book.remove(book.active)
    pos = [po if isinstance(po, tuple) else (po, "") for po in pos]
    about, pos = pos, [code for code, _text in pos]

    def sheet_for(title, heading):
        return new_sheet(book, title, heading)

    places = []
    for index, exam in enumerate(exams):
        sheet = sheet_for(exam["name"], f"{course_code} {course_name}, {exam['name']}")
        sheet.page_setup.fitToHeight = 0  # as many pages as the class needs
        questions = exam["questions"] or [{"name": f"{_('Question')} {i + 1}", "topic": "", "max": None, "los": {}} for i in range(5)]
        n, last = len(questions), col(FIRST_QUESTION + len(questions) - 1)
        put(sheet, 2, 3, _("Share of the course (%)"), bold=True, center=False)
        put(sheet, 2, FIRST_QUESTION, exam["percent"], typed=True)
        put(sheet, 4, 3, _("LO x QUESTION"), head=True, center=False)
        points = 5 + len(los)
        mean, head = points + 1, points + 3
        first = head + 1
        end = first + len(people) + SPARE - 1
        put(sheet, points, 3, _("Points"), bold=True, center=False)
        put(sheet, mean, 3, _("Class mean"), bold=True, center=False)
        for j, lo in enumerate(los):
            put(sheet, 5 + j, 3, lo[0], bold=True, center=False)
        for c, label in enumerate((_("Student number"), _("First name"), _("Last name")), start=1):
            put(sheet, head, c, label, head=True, center=False)
        for q, question in enumerate(questions):
            c = FIRST_QUESTION + q
            put(sheet, 3, c, question.get("topic") or None).alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            put(sheet, 4, c, question["name"], head=True)
            put(sheet, head, c, question["name"], head=True)
            for j, lo in enumerate(los):
                put(sheet, 5 + j, c, question["los"].get(lo[0], 0), typed=True)
            put(sheet, points, c, question["max"], typed=True)
            span = f"{col(c)}{first}:{col(c)}{end}"
            fair = f'{span},"<="&{col(c)}{points}'  # 15 of 9 is a mark to check, not one to count
            put(sheet, mean, c, f'=IF(COUNTIF({fair})=0,"",AVERAGEIF({fair}))', bold=True, form="0.0")
            sheet.column_dimensions[col(c)].width = 15
        total = FIRST_QUESTION + n
        for r in (4, head):
            put(sheet, r, total, _("Total"), head=True)
        put(sheet, points, total, f"=SUM({col(FIRST_QUESTION)}{points}:{last}{points})", bold=True, form="0.##")
        span = f"{col(total)}{first}:{col(total)}{end}"
        put(sheet, mean, total, f'=IF(COUNT({span})=0,"",AVERAGE({span}))', bold=True, form="0.0")
        levels = DataValidation(type="whole", operator="between", formula1="0", formula2="5", showErrorMessage=True, error=_("A level is a whole number from 0 to 5."))
        sheet.add_data_validation(levels)
        if los:
            levels.add(f"{col(FIRST_QUESTION)}5:{last}{4 + len(los)}")
        for s in range(len(people) + SPARE):
            r, who = first + s, people[s] if s < len(people) else ("", "", {})
            put(sheet, r, 1, who[0] or None, center=False, typed=True).number_format = "@"
            for c, part in zip((2, 3), names(who[1]), strict=True):
                put(sheet, r, c, part or None, center=False, typed=True)
            marks = who[2].get(index)
            for q in range(n):
                put(sheet, r, FIRST_QUESTION + q, (_("absent") if q == 0 else None) if marks == "absent" else marks[q] if marks else None, typed=True)
            row = f"{col(FIRST_QUESTION)}{r}:{last}{r}"
            put(sheet, r, total, f'=IF(COUNT({row})=0,"",SUM({row}))', bold=True, form="0.##")
        parts = [names(who[1]) for who in people]
        sheet.column_dimensions["A"].width = wide([who[0] for who in people], 20)
        sheet.column_dimensions["B"].width = wide([given for given, _family in parts], 20)
        sheet.column_dimensions["C"].width = wide([family for _given, family in parts], 26)
        sheet.column_dimensions[col(total)].width = 12
        for r in (3, 4, head):
            tall(sheet, r)
        sheet.freeze_panes = sheet.cell(first, FIRST_QUESTION)
        places.append({"sheet": sheet, "n": n, "points": points, "mean": mean, "first": first, "total": total})

    # How much each LO serves each PO holds for the whole course, so it is written once.
    sheet = sheet_for(_("PO x LO"), _("%(course)s, how much each LO serves each PO (0 to 5)") % {"course": course_code})
    put(sheet, 3, 1, _("PO x LO"), head=True, center=False)
    for j, lo in enumerate(los):
        put(sheet, 3, 2 + j, lo[0], head=True)
        sheet.column_dimensions[col(2 + j)].width = 12
    for i, po in enumerate(pos):
        put(sheet, 4 + i, 1, po, bold=True, center=False)
        for j, lo in enumerate(los):
            put(sheet, 4 + i, 2 + j, matrix.get((po, lo[0]), 0), typed=True)
    sheet.column_dimensions["A"].width = 14
    _results(sheet_for(_("Result"), _("%(course)s, what the exams say about each LO and PO, out of 100") % {"course": course_code}), sheet, los, pos, places)
    _texts(new_sheet(book, _("PO and LO"), _("%(course)s, what each LO and PO says") % {"course": course_code}), los, about)
    _guide(new_sheet(book, _("How it is calculated"), _("How the scores are calculated")))
    if front:
        front(book, places)
    return saved(book)


def _table(sheet, r, heads, rows):
    """A two column table of texts from row r. Returns the row after it."""
    for c, text in enumerate(heads, start=1):
        put(sheet, r, c, text, head=True, center=False)
    for line in rows:
        r += 1
        for c, text in enumerate(line, start=1):
            put(sheet, r, c, text, bold=c == 1, center=False, wrap=True)
        tall(sheet, r)
    return r + 2


def _texts(sheet, los, pos):
    """What LO and PO mean, then every one of them in full."""
    sheet.column_dimensions["A"].width, sheet.column_dimensions["B"].width = 26, 100
    r = _table(sheet, 3, (_("Short name"), _("Meaning")), (
        (_("LO, learning outcome"), _("What a student can do at the end of this course.")),
        (_("PO, program outcome"), _("What a graduate of the department can do. Every course serves some of them.")),
    ))
    r = _table(sheet, r, ("LO", _("Learning outcome")), los)
    _table(sheet, r, ("PO", _("Program outcome")), pos)


def _guide(sheet):
    """How the Result sheet comes about, in words and with one small example."""
    sheet.column_dimensions["A"].width, sheet.column_dimensions["B"].width = 30, 100
    r = _table(sheet, 3, (_("In the sheets"), _("Meaning")), (
        (_("Blue cell"), _("Yours to fill in. The other cells are calculated.")),
        (_("Pink cell"), _("Please check: the mark was hard to read, is missing, or is more than the points of the question. The class mean leaves out a mark above the points.")),
        (_("Level, 0 to 5"), _("How much a question measures an LO, or an LO serves a PO. 0 is not at all, 5 is the most.")),
        (_("Points"), _("The most a student can get from the question.")),
        (_("Share of the course (%)"), _("How much the exam counts in the course grade.")),
    ))
    r = _table(sheet, r, (_("Step"), _("Calculation")), (
        (_("1. LO in one exam"), _("Sum of level × class mean of every question, divided by the sum of level × points, times 100.")),
        (_("2. LO in the course"), _("The mean of the exams, each counted by its share of the course. An exam without marks is left out.")),
        (_("3. PO in the course"), _("The mean of the LOs, each counted by its level for that PO.")),
        (_("4. PO of a student"), _("aculator joins the courses of a student, each counted by its ECTS credits. This is on the pages, not in this file.")),
    ))
    _table(sheet, r, (_("Example"), _("Calculation")), (
        (_("The marks"), _("The first question is worth 20 points, has level 4 and a class mean of 12. The second is worth 10 points, has level 2 and a class mean of 8.")),
        (_("The LO in this exam"), _("(4 × 12 + 2 × 8) / (4 × 20 + 2 × 10) × 100 = 64")),
    ))


def names(name):
    """(first names, last name); "Paper 1" has no last name."""
    given, _space, family = name.rpartition(" ") if not name[-1:].isdecimal() else ("", "", name)
    return (given, family) if given else (family, "")


def ref(sheet):
    return "'" + sheet.title.replace("'", "''") + "'!"


def _results(sheet, links, los, pos, places):
    """What the exams say about each LO and PO, by formula, from the class means and the levels."""
    put(sheet, 3, 1, _("Outcome"), head=True, center=False)
    for i, place in enumerate(places):
        put(sheet, 3, 2 + i, place["sheet"].title, head=True)
        sheet.column_dimensions[col(2 + i)].width = 16
    tall(sheet, 3)
    total = 2 + len(places)
    put(sheet, 3, total, _("Course"), head=True)
    for j, lo in enumerate(los):
        r = 4 + j
        put(sheet, r, 1, lo[0], bold=True, center=False)
        up, down = [], []
        for i, place in enumerate(places):
            s, cs = ref(place["sheet"]), [col(FIRST_QUESTION + q) for q in range(place["n"])]
            got = "+".join(f'IF({s}{c}{place["mean"]}="",0,{s}{c}{5 + j}*{s}{c}{place["mean"]})' for c in cs)
            most = "+".join(f'IF({s}{c}{place["mean"]}="",0,{s}{c}{5 + j}*{s}{c}{place["points"]})' for c in cs)
            cell, share = f"{col(2 + i)}{r}", f"{s}{col(FIRST_QUESTION)}2"
            put(sheet, r, 2 + i, f'=IF(({most})=0,"",({got})/({most})*100)', form="0.0")
            up.append(f'IF({cell}="",0,{cell}*{share})')
            down.append(f'IF({cell}="",0,{share})')
        if places:
            put(sheet, r, total, f'=IF(({"+".join(down)})=0,"",({"+".join(up)})/({"+".join(down)}))', bold=True, form="0.0")
    at, s = 5 + len(los), ref(links)
    for i, po in enumerate(pos):
        put(sheet, at + i, 1, po, bold=True, center=False)
        for c in range(2, total + 1) if places and los else ():
            pairs = [(f"{s}{col(2 + j)}{4 + i}", f"{col(c)}{4 + j}") for j in range(len(los))]
            up = "+".join(f'IF({v}="",0,{w}*{v})' for w, v in pairs)
            down = "+".join(f'IF({v}="",0,{w})' for w, v in pairs)
            put(sheet, at + i, c, f'=IF(({down})=0,"",({up})/({down}))', bold=c == total, form="0.0")
    sheet.column_dimensions["A"].width = 14


def _tab(book, name):
    base = re.sub(r"[\[\]:*?/\\']", " ", name).strip()[:31] or "Sınav"
    if "Ç" in base:  # Numbers loses the formulas that point to a sheet with this letter in its name
        base = base.translate(str.maketrans("ÇĞİÖŞÜçğıöşü", "CGIOSUcgiosu"))
    title, n = base, 2
    while title.casefold() in {s.title.casefold() for s in book.worksheets}:
        title, n = f"{base[:27]} {n}", n + 1
    return title


# Reading

NUMBER_HEADS = {"studentnumber", "ogrencinumarasi", "ogrencino"}


def _tabs(data):
    """[(title, rows of values)], or [] for a file that cannot be opened."""
    try:
        book = open_workbook(data)
        return [(sheet.title, [list(row) for row in sheet.iter_rows(max_row=min(sheet.max_row, ROWS), max_col=min(sheet.max_column, COLUMNS), values_only=True)])
                for sheet in book.worksheets[:TABS]]
    except DAMAGED:
        return []


def _by_rows(tabs):
    """Our own workbook (write): the questions across, the students down."""
    matrix, exams = {}, []
    for _name, grid in tabs:
        if at := _find(grid, "poxlo", "pcxoc"):
            matrix = matrix or _matrix(grid, *at)
    for name, grid in tabs:
        at = _find(grid, "loxquestion", "ocxsoru", "loxsoru")
        if not at or at[1] != FIRST_QUESTION - 2:
            continue
        r, c = at
        columns = []
        for i in range(c + 1, len(grid[r])):
            if not text(grid[r][i]) or columns and key(grid[r][i]) in ("total", "toplam"):  # homework may have one part called so
                break
            columns.append(i)
        questions = [{"name": text(grid[r][i])[:40], "topic": text(_at(grid, r - 1, i)), "max": None, "los": {}} for i in columns]
        row = r + 1
        while (lo := _code(_at(grid, row, c), "oc|lo")) is not None:
            for q, i in enumerate(columns):
                if level := _level(_at(grid, row, i)):
                    questions[q]["los"][f"LO{lo}"] = level
            row += 1
        for q, i in enumerate(columns):
            questions[q]["max"] = number(_at(grid, row, i))
        head = next((n for n in range(row, len(grid)) if key(_at(grid, n, 0)) in NUMBER_HEADS), None)
        if head is None or not questions or any(not q["max"] or q["max"] <= 0 for q in questions) or len({key(q["name"]) for q in questions}) < len(questions):
            continue
        students, over = [], 0
        for line in grid[head + 1:]:
            no, who = text(line[0]), " ".join(filter(None, (text(_at([line], 0, i)) for i in (1, 2))))
            raw = [_at([line], 0, i) for i in columns]
            words = {key(value) for value in raw if isinstance(value, str)}
            if words & LEFT or not (no or who):
                continue
            scores = [None if s is None or s < 0 else s for s in map(number, raw)]
            over += sum(s is not None and s > q["max"] for s, q in zip(scores, questions, strict=True))
            students.append({"number": no, "name": who[:150], "scores": scores, "absent": bool(words & ABSENT) and all(s is None for s in scores)})
        share = number(_at(grid, r - 2, c + 1))
        exams.append({"name": text(name)[:100], "percent": share if share is not None and 0 <= share <= 100 else None, "questions": questions, "matrix": matrix, "students": students, "over": over})
    return exams


def _matrix(grid, r, c):
    """PO x LO with the LOs across, from its corner cell."""
    found, heads = {}, {i: lo for i in range(c + 1, len(grid[r])) if (lo := _code(grid[r][i], "oc|lo")) is not None}
    for row in range(r + 1, len(grid)):
        po = _code(_at(grid, row, c), "pc|po")
        if po is None:
            break
        for i, lo in heads.items():
            found[f"PO{po}", f"LO{lo}"] = _level(_at(grid, row, i))
    return found


def _starts(value, letters):
    """The number in "LO 3: Explain ..." too, not only in "LO3"."""
    found = re.match(rf"\W*(?:{letters})[\s._-]*(\d{{1,2}})(?!\d)", str(value if value is not None else "").translate(FOLD).lower())
    return int(found[1]) if found else None


def links(data, exam_name, asked):
    """The levels in a file: {"los": {question key: {LO: level}}, "matrix": {(PO, LO): level}, "wrong": n, "other": [names]}.

    asked: the names of the exam's questions. The file is a workbook of ours, the faculty's form, or a plain table with
    LOs on one side and the questions, or the POs, on the other. Students in it are not looked at. wrong: levels that
    are not whole numbers from 0 to 5. other: questions of the file the exam does not have.
    """
    tabs, wanted = _tabs(data), {key(name) for name in asked}
    out = {"los": {}, "matrix": {}, "wrong": 0, "other": []}

    def level(value):
        found = number(value)
        if found is None:
            out["wrong"] += value not in (None, "") and bool(text(value))
            return 0
        out["wrong"] += found != int(found) or not 0 <= found <= 5
        return max(0, min(5, round(found)))

    # Of several exams in the file: the one of this name, else the one whose questions these are.
    def fits(tab):
        name, grid = tab
        cells = {key(value) for row in grid for value in row if value is not None}
        return key(name) == key(exam_name), len(wanted & cells)

    for name, grid in sorted(tabs, key=fits, reverse=True):
        for r, row in enumerate(grid):
            for kind, letters in (("lo", "oc|lo|clo|co"), ("po", "pc|po")):
                heads = {i: n for i, value in enumerate(row) if (n := _starts(value, letters)) is not None}
                if len(heads) < 2 and not (heads and r + 1 < len(grid)):
                    continue
                left = min(heads)
                for below in grid[r + 1:]:
                    label = next((below[i] for i in range(min(left, len(below)) - 1, -1, -1) if text(below[i])), None)
                    if label is None:
                        break
                    lo, po = _starts(label, "oc|lo|clo|co"), _starts(label, "pc|po")
                    if kind == "lo" and po is not None:
                        pairs = {(f"PO{po}", f"LO{n}"): i for i, n in heads.items()}
                    elif kind == "po" and lo is not None:
                        pairs = {(f"PO{n}", f"LO{lo}"): i for i, n in heads.items()}
                    elif kind == "lo" and key(label) in wanted and key(label) not in out["los"]:
                        out["los"][key(label)] = {f"LO{n}": found for i, n in heads.items() if (found := level(_at([below], 0, i)))}
                        continue
                    else:
                        break
                    if not pairs.keys() <= out["matrix"].keys():
                        out["matrix"].update({pair: level(_at([below], 0, i)) for pair, i in pairs.items()})
            # The questions across, the LOs down.
            heads = {i: key(value) for i, value in enumerate(row) if key(value) in wanted}
            if not heads or out["los"]:
                continue
            left, found, last = min(heads), {}, r
            for n, below in enumerate(grid[r + 1:], start=r + 1):
                label = next((below[i] for i in range(min(left, len(below)) - 1, -1, -1) if text(below[i])), None)
                if (lo := _starts(label, "oc|lo|clo|co")) is None:
                    break
                last = n
                for i, question in heads.items():
                    if (value := level(_at([below], 0, i))):
                        found.setdefault(question, {})[f"LO{lo}"] = value
            if last > r:
                out["los"] = found or {question: {} for question in heads.values()}
                out["other"] = [text(row[i]) for i in range(left, len(row)) if text(row[i]) and key(row[i]) not in wanted | {"total", "toplam"} and _starts(row[i], "oc|lo|pc|po") is None]
    return out


def read(data):
    """[{"name", "percent", "questions", "students", "matrix", "over"}] of the exams in the file, or [] when it is not such a form."""
    tabs = _tabs(data)
    found = [exam for name, grid in tabs if (exam := _exam(name, grid))]
    return found or _by_rows(tabs) or _own_layout(tabs)


BESIDE = {"attendance(%)": "attendance", "devam(%)": "attendance", "lettergrade": "letter", "harfnotu": "letter", "note": "note", "not": "note"}


def beside(data):
    """What our first sheet has beside the exams: [{"number", "name", "attendance", "letter", "note", "work": {heading: percent}}]."""
    for _name, grid in _tabs(data):
        head = next((r for r, row in enumerate(grid) if row and key(row[0]) in NUMBER_HEADS and {key(v) for v in row} & {"averagesofar", "suanakadarkiortalama"}), None)
        if head is None:
            continue
        kinds = {i: BESIDE[key(v)] for i, v in enumerate(grid[head]) if key(v) in BESIDE}
        works = {i: text(v) for i, v in enumerate(grid[head]) if 3 <= i < min(kinds, default=3) and text(v)}
        most = next((row for row in grid[:head] if len(row) > 2 and key(row[2]) in ("outof", "tampuan")), [])
        out = []
        for line in grid[head + 1:]:
            who = {"number": text(line[0]), "name": " ".join(filter(None, map(text, line[1:3])))}
            if not (who["number"] or who["name"]):
                continue
            given = {}
            for i, name in works.items():
                mark, whole = number(line[i]), number(most[i]) if i < len(most) else None
                if mark is not None and whole and 0 <= mark <= whole:
                    given[name] = round(mark / whole * 100, 4)
            out.append({**who, "work": given, **{kind: number(line[i]) if kind == "attendance" else text(line[i]) for i, kind in kinds.items()}})
        return out
    return []


def _find(grid, *labels):
    return next(((r, c) for r, row in enumerate(grid) for c, value in enumerate(row) if isinstance(value, str) and key(value) in labels), None)


def _at(grid, r, c):
    return grid[r][c] if 0 <= r < len(grid) and 0 <= c < len(grid[r]) else None


def _exam(name, grid):
    marks, points = _find(grid, "soruxogrenci", "questionxstudent"), _find(grid, "puanagirligi(pa)", "points")
    levels, serve = _find(grid, "ocxsoru", "loxquestion"), _find(grid, "pcxoc", "poxlo")
    if not marks or not points:
        return None
    questions, by_key = [], {}
    r, c = points
    for row in range(r + 1, min(len(grid), r + 31)):
        label = text(_at(grid, row, c)).rstrip(":")
        most = number(_at(grid, row, c + 1))
        if not label:
            break
        if most is None or most <= 0 or key(label) in by_key:
            continue
        by_key[key(label)] = len(questions)
        questions.append({"name": label[:40], "topic": "", "max": most, "los": {}})
    if not questions:
        return None
    if levels:
        r, c = levels
        columns = {by_key[key(_at(grid, r + 1, i))]: i for i in range(c + 2, len(grid[r])) if key(_at(grid, r + 1, i)) in by_key}
        for row in range(r + 2, min(len(grid), r + 32)):
            lo = _code(_at(grid, row, c + 1), "oc|lo")
            if lo is None:
                break
            for q, i in columns.items():
                if level := _level(_at(grid, row, i)):
                    questions[q]["los"][f"LO{lo}"] = level
    matrix = {}
    if serve:
        r, c = serve
        heads = {i: lo for i in range(c + 2, min(len(grid[r]), c + 32)) if (lo := _code(_at(grid, r + 1, i), "oc|lo")) is not None}
        for row in range(r + 2, min(len(grid), r + 32)):
            po = _code(_at(grid, row, c + 1), "pc|po")
            if po is None:
                break
            for i, lo in heads.items():
                matrix[f"PO{po}", f"LO{lo}"] = _level(_at(grid, row, i))
    share = next((number(value) for row in grid[:3] for i, cell in enumerate(row) if isinstance(cell, str) and "geneln" in key(cell)
                  for value in row[i + 1:i + 9] if number(value) is not None), None)
    return {"name": text(name)[:100], "percent": share if share is not None and 0 <= share <= 100 else None, "questions": questions, "matrix": matrix, **_students(grid, marks, by_key, questions)}


def _students(grid, marks, by_key, questions):
    r, c = marks
    rows, names, numbers = {}, [], None
    for row in range(r + 1, min(len(grid), r + 36)):
        label = key(_at(grid, row, c))
        if label in by_key:
            rows[by_key[label]] = row
        elif label in ("ogrencino", "ogrencinumarasi", "studentnumber"):
            numbers = row
        elif label.startswith("puanagirligi"):
            break
        elif not rows and row <= r + 2:
            names.append(row)
    students, over = [], 0
    for i in range(c + 1, max(map(len, grid))):
        name = " ".join(filter(None, (text(_at(grid, row, i)) for row in names)))
        no = text(_at(grid, numbers, i)) if numbers is not None else ""
        raw = [_at(grid, rows[q], i) if q in rows else None for q in range(len(questions))]
        words = {key(value) for value in raw if isinstance(value, str)}
        if words & LEFT or not (name or no):
            continue
        scores = [number(value) for value in raw]
        scores = [None if s is None or s < 0 else s for s in scores]
        over += sum(s is not None and s > q["max"] for s, q in zip(scores, questions, strict=True))
        students.append({"number": no, "name": name[:150], "scores": scores, "absent": bool(words & ABSENT) and all(s is None for s in scores)})
    return {"students": students, "over": over}


def _own_layout(tabs):
    """The mark sheet this program makes (gradebook.py): questions in columns, students below, names on the first tab."""
    people, shares, matrix, exams = [], {}, {}, []
    first = tabs[0][1] if tabs else []
    head = next((r for r, row in enumerate(first) if len(row) > 1 and key(row[0]) in ("studentnumber", "ogrencinumarasi")), None)
    if head is None or not _find(first, "shareofthegrade(%)", "notpayi(%)", "notunpayi(%)") and head < 1:
        return []
    for row in first[head + 1:]:
        people.append((text(row[0]), text(row[1])))
    for i, name in enumerate(first[head]):
        if i > 1 and name:
            shares[key(name)] = number(_at(first, head - 1, i))
    for _name, grid in tabs[1:]:
        if grid and (at := _find(grid, "poxlo", "pcxoc")) and not _find(grid, "loxquestion", "ocxsoru"):
            r, c = at
            heads = {i: lo for i in range(c + 2, len(grid[r])) if (lo := _code(_at(grid, r, i), "oc|lo")) is not None}
            for row in range(r + 1, len(grid)):
                po = _code(_at(grid, row, c), "pc|po")
                if po is None:
                    break
                for i, lo in heads.items():
                    matrix[f"PO{po}", f"LO{lo}"] = _level(_at(grid, row, i))
    for name, grid in tabs[1:]:
        at = _find(grid, "loxquestion", "ocxsoru", "loxsoru")
        if not at:
            continue
        r, c = at
        columns = []
        for i in range(c + 1, len(grid[r])):
            if not text(grid[r][i]) or columns and key(grid[r][i]) in ("total", "toplam"):  # homework may have one part called so
                break
            columns.append(i)
        questions = [{"name": text(grid[r][i])[:40], "topic": text(_at(grid, r - 1, i)), "max": None, "los": {}} for i in columns]
        row = r + 1
        while (lo := _code(_at(grid, row, c), "oc|lo")) is not None:
            for q, i in enumerate(columns):
                if level := _level(_at(grid, row, i)):
                    questions[q]["los"][f"LO{lo}"] = level
            row += 1
        for q, i in enumerate(columns):
            questions[q]["max"] = number(_at(grid, row, i))
        start = next((n + 1 for n in range(row + 1, len(grid)) if key(_at(grid, n, 0)) in ("studentnumber", "ogrencinumarasi")), None)
        if not questions or start is None or any(not q["max"] or q["max"] <= 0 for q in questions):
            continue
        students = []
        for n, (no, who) in enumerate(people):
            scores = [number(_at(grid, start + n, i)) for i in columns]
            if (no or who) and any(s is not None for s in scores):
                students.append({"number": no, "name": who, "scores": scores, "absent": False})
        exams.append({"name": text(name)[:100], "percent": shares.get(key(name)), "questions": questions, "matrix": matrix, "students": students,
                      "over": sum(s is not None and s > q["max"] for p in students for s, q in zip(p["scores"], questions, strict=True))})
    return exams
