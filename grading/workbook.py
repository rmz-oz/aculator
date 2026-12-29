"""The workbook of an exam for Google Sheets or Excel, filled in: the course's mark table, then the exam itself.

The first sheet has a row per student and a column per piece of graded work, with what an instructor keeps beside
them. Then comes a sheet per exam with marks per question (faculty.py): which question measures which LO, and a row per
student again; after them PO x LO and the results. An exam's column on the first sheet is the total of its own sheet, so
one correction carries through, and the file of the final still has the midterm in it.
"""

from django.utils.translation import gettext as _
from openpyxl.styles import PatternFill
from openpyxl.utils import get_column_letter as col

from . import cover, faculty, marksheet
from .ring import outcome_texts

LOOK = PatternFill("solid", fgColor="FBE3E6")
HEADS, FIRST = 8, 9  # rows of the headings and of the first student


def _of_session(exam, session):
    """The exam as one table from the phone has it, which may have other parts than the exam on the page."""
    names = {seat.student.username: seat.student.get_full_name() for seat in exam.offering.enrollments.select_related("student")}
    rows = []
    for paper in session.sheets.all():
        key, n = paper.student_number, len(session.question_max)
        name = names.get(key) or paper.name or key
        unsure = [i for i in range(n) if i not in paper.edited and (i >= len(paper.confidence) or paper.confidence[i] < cover.SURE)]
        rows.append({"key": key, "number": "" if key == name else key, "name": name, "scores": paper.scores, "absent": paper.absent, "unsure": unsure, "total": None})
    known = {q["name"]: q for q in exam.questions}
    return [{"name": label, "topic": known.get(label, {}).get("topic", ""), "max": most, "los": known.get(label, {}).get("los", {})} for label, most in session.columns], rows


def build(exam, session=None):
    """The bytes of the workbook. session: the table whose papers count, when it is one from the phone."""
    offering = exam.offering
    found = marksheet.state(offering)
    works = found["exams"]
    this = next((e for e in works if e["id"] == exam.pk), None)
    if this is None:  # a makeup exam has no column of its own on the mark sheet
        this = {"id": exam.pk, "name": exam.name, "percent": None, "questions": [], "rows": []}
        works = [*works, this]
    if session:
        questions, rows = _of_session(exam, session)
        read = {row["key"] for row in rows}
        rest = [row for row in this["rows"] if row["key"] not in read]
        if [(q["name"], q["max"]) for q in questions] != [(q["name"], q["max"]) for q in this["questions"]]:  # marks of other parts do not fit this table
            rest = [{**row, "scores": [None] * len(questions), "unsure": []} for row in rest if row["in_class"]]
        this.update(questions=questions, rows=rows + rest)  # papers of an earlier table stay

    people = {}
    for work in works:
        for row in work["rows"]:
            people.setdefault(row["key"], (row["number"], row["name"]))
    order = sorted(people, key=lambda k: (marksheet._in_order(people[k][1] or people[k][0]), marksheet._in_order(people[k][0])))
    detailed = [work for work in works if work is this or work["questions"] and any(s is not None for row in work["rows"] for s in row["scores"])]
    by_key = [{row["key"]: row for row in work["rows"]} for work in detailed]

    def marks(key):
        found = {}
        for i, rows in enumerate(by_key):
            row = rows.get(key)
            if row and row["absent"]:
                found[i] = "absent"
            elif row and any(s is not None for s in row["scores"]):
                found[i] = row["scores"]
        return found

    matrix = {(po, lo): level for po, line in found["matrix"].items() for lo, level in line.items()}
    points = dict(offering.assessments.values_list("pk", "max_score"))

    def front(book, places):
        for place, work, rows in zip(places, detailed, by_key, strict=True):
            for s, key in enumerate(order):
                for q in _to_check(rows.get(key), work["questions"]):
                    place["sheet"].cell(place["first"] + s, faculty.FIRST_QUESTION + q).fill = LOOK
        totals = {work["id"]: place for work, place in zip(detailed, places, strict=True)}
        sheet = faculty.new_sheet(book, _("Marks"), f"{offering.course.code} {offering.course.name}, {offering.term}")
        book.move_sheet(sheet, -(len(book.worksheets) - 1))
        book.active = 0
        for other in book.worksheets:
            other.sheet_view.tabSelected = other is sheet
        _marks(sheet, offering, works, [(key, *people[key]) for key in order], points,
               {pk: lambda s, place=place: f"{faculty.ref(place['sheet'])}{col(place['total'])}{place['first'] + s}" for pk, place in totals.items()}, this)

    return faculty.write(
        offering.course.code, offering.course.name, [(lo["code"], lo["text"]) for lo in found["los"]] or [(f"LO{n}", "") for n in range(1, 6)],
        outcome_texts(), matrix, detailed, [(*people[key], marks(key)) for key in order], front=front,
    )


def _to_check(row, questions):
    """The questions of a paper to look at: read with doubt, left empty, or above the points of the question."""
    if not row or row["absent"] or all(s is None for s in row["scores"]):
        return []
    return [i for i, (score, q) in enumerate(zip(row["scores"], questions, strict=False)) if i in row["unsure"] or score is None or score > q["max"]]


def _marks(sheet, offering, works, people, points, cells, this):
    def put(r, c, value, **look):
        return faculty.put(sheet, r, c, value, **look)

    first, end = 4, FIRST + max(len(people), 1) - 1
    after = first + len(works)
    heads = [_("Student number"), _("First name"), _("Last name"), *[w["name"] for w in works],
             _("Attendance (%)"), _("Average so far"), _("Letter grade"), _("Note"), _("Please check")]
    for c, head in enumerate(heads, start=1):
        put(HEADS, c, head, head=True, center=c >= first)
        sheet.column_dimensions[col(c)].width = 16 if c < after + 3 else 30
    parts = [faculty.names(name) for _key, _number, name in people]
    for c, texts, least in ((1, [number for _key, number, _name in people], 20), (2, [given for given, _family in parts], 20), (3, [family for _given, family in parts], 20)):
        sheet.column_dimensions[col(c)].width = faculty.wide(texts, least)
    # Above the students, apart from them: what every piece of work is worth and how the class did.
    put(3, 3, _("Work"), head=True, center=False)
    for r, label in ((4, _("Out of")), (5, _("Weight (%)")), (6, _("Class mean"))):
        put(r, 3, label, bold=True, center=False)
    for i, work in enumerate(works):
        put(3, first + i, work["name"], head=True)
    put(3, after, _("Attendance (%)"), head=True)
    put(3, after + 1, _("Average so far"), head=True)
    for r in (4, 5):
        for c in (after, after + 1):
            put(r, c, None)
    out_of = {}
    for i, work in enumerate(works):
        c = first + i
        out_of[work["id"]] = sum(q["max"] for q in work["questions"]) if any(s is not None for row in work["rows"] for s in row["scores"]) else float(points.get(work["id"], 100))
        put(4, c, out_of[work["id"]], typed=True)
        put(5, c, work["percent"], typed=True)
    for c in range(first, after + 2):
        area = f"{col(c)}{FIRST}:{col(c)}{end}"
        put(6, c, f'=IF(COUNT({area})=0,"",AVERAGE({area}))', bold=True, form="0.0")
    by_work = {work["id"]: {row["key"]: row for row in work["rows"]} for work in works}
    for s, (key, number, name) in enumerate(people):
        r, kept = FIRST + s, offering.beside.get(key, {})  # what an uploaded file had beside the marks
        given, family = faculty.names(name)
        put(r, 1, number or None, center=False).number_format = "@"
        put(r, 2, given or None, center=False)
        put(r, 3, family or None, center=False)
        notes = []
        for i, work in enumerate(works):
            c, row = first + i, by_work[work["id"]].get(key)
            typed = row and any(x is not None for x in row["scores"])
            if row and row["absent"]:
                put(r, c, 0, typed=True)
                notes.append(_("%(exam)s: absent") % {"exam": work["name"]})
            elif typed and work["id"] in cells:
                put(r, c, f"={cells[work['id']](s)}", form="0.##")
            elif typed:
                put(r, c, sum(x or 0 for x in row["scores"]), typed=True)
            else:
                total = row["total"] if row and row["total"] is not None else kept.get("work", {}).get(str(work["id"]))
                put(r, c, None if total is None else round(total / 100 * out_of[work["id"]], 2), typed=True)
        put(r, after, kept.get("attendance"), typed=True)
        have = [(f"{col(first + i)}{r}", f"{col(first + i)}$4", f"{col(first + i)}$5") for i in range(len(works))]
        up = "+".join(f"IF(ISNUMBER({m}),{m}/{o}*{w},0)" for m, o, w in have)
        down = "+".join(f"IF(ISNUMBER({m}),{w},0)" for m, _o, w in have)
        put(r, after + 1, f'=IF(({down})=0,"",({up})/({down})*100)', bold=True, form="0.0")
        put(r, after + 2, kept.get("letter") or None, typed=True)
        put(r, after + 3, ", ".join([*filter(None, [kept.get("note")]), *notes]) or None, typed=True, center=False)
        look = _to_check(by_work[this["id"]].get(key), this["questions"])
        put(r, after + 4, ", ".join(this["questions"][i]["name"] for i in look) or None, center=False)
        if look:
            sheet.cell(r, after + 4).fill = LOOK
    for r in (3, HEADS):
        faculty.tall(sheet, r, 24)
    sheet.freeze_panes = sheet.cell(FIRST, first)
