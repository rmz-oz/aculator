"""The accreditation file: every program outcome with its result, its evidence and what is done about it, as one PDF.

MÜDEK asks how the outcomes are measured, for the evidence, and how the results are used to improve. Only class
means are in it, no student. The numbers are those of the department page (department.py).
"""

from decimal import Decimal
from io import BytesIO
from xml.sax.saxutils import escape

from django.utils import timezone
from django.utils.formats import date_format, number_format
from django.utils.translation import gettext as _
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from .demo import is_demo_database
from .department import overview, term_matrix
from .department_export import BAND, BOLD, INK, MUTED, RED, REGULAR, _fonts, _footer
from .models import AssessmentLOWeight, LOPOWeight
from .ring import outcome_names


def evidence(term):
    """{PO id: [{"course", "name", "mean", "outcomes": [(LO code, text, level, [assessment names])]}]} of one term."""
    matrix = term_matrix(term)
    means = {row["offering"].pk: dict(zip((po.pk for po in matrix["pos"]), row["scores"], strict=True)) for row in matrix["courses"]}
    measured_by = {}
    for lo, name in (AssessmentLOWeight.objects.filter(assessment__offering__term=term, weight__gt=0, assessment__grades__isnull=False)
                     .distinct().order_by("assessment__held_on", "assessment__name").values_list("learning_outcome", "assessment__name")):
        measured_by.setdefault(lo, []).append(name)
    levels = {}
    weights = LOPOWeight.objects.filter(learning_outcome__offering__term=term, weight__gt=0).select_related(
        "component", "learning_outcome__offering__course")
    for weight in weights:
        key = (weight.component.program_outcome_id, weight.learning_outcome)
        levels[key] = max(levels.get(key, 0), weight.weight)
    found = {}
    for (po, lo), level in sorted(levels.items(), key=lambda x: (x[0][1].offering.course.code, x[0][1].code)):
        if lo.pk not in measured_by:
            continue
        courses = found.setdefault(po, {})
        course = courses.setdefault(lo.offering_id, {
            "course": lo.offering.course.code, "name": lo.offering.course.name,
            "mean": means.get(lo.offering_id, {}).get(po), "outcomes": [],
        })
        course["outcomes"].append((lo.code, lo.description, level, measured_by[lo.pk]))
    return {po: list(courses.values()) for po, courses in found.items()}


def accreditation_pdf():
    """A4 portrait; returns bytes, or None before anything has been scored."""
    found = overview()
    if not found["terms"]:
        return None
    _fonts()
    target = Decimal(found["target"])
    ink, muted, red, band = (colors.HexColor(f"#{c}") for c in (INK, MUTED, RED, BAND))

    def style(size, leading, bold=False, color=ink, before=0, after=0):
        return ParagraphStyle(f"s{size}{bold}{color}{before}", fontName=BOLD if bold else REGULAR, fontSize=size, leading=leading,
                              textColor=color, spaceBefore=before, spaceAfter=after)

    title, heading, small = style(24, 28, True, after=8), style(14, 18, True, before=20, after=6), style(10.5, 14, True, before=8, after=3)
    text, cell, cell_bold = style(9.5, 14, after=5), style(8.5, 11.5), style(8.5, 11.5, True)
    grid = [
        ("VALIGN", (0, 0), (-1, -1), "TOP"), ("ROWBACKGROUNDS", (0, 1), (-1, -1), [band, colors.white]),
        ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]
    head = style(8.5, 11.5, True, muted)

    def score(value):
        if value is None:
            return Paragraph("", cell)
        return Paragraph(number_format(value, 1), style(8.5, 11.5, True, red) if value < target else cell)

    def table(titles, rows, widths):
        return Table([[Paragraph(escape(t), head) for t in titles], *rows], colWidths=[w * mm for w in widths], repeatRows=1, style=TableStyle(grid))

    names, newest, terms = outcome_names(), found["terms"][-1], found["terms"]
    proof = evidence(newest)
    met = [row for row in found["rows"] if row["measured"] and not row["below"]]
    unmeasured = [row["po"].code for row in found["rows"] if not row["measured"]]
    values = {"all": len(found["rows"]), "met": len(met), "below": found["below_count"], "target": found["target"]}
    summary = _("%(met)s of %(all)s program outcomes reach the target of %(target)s, %(below)s are below it.") % values
    if unmeasured:
        summary += " " + _("Not measured by any course: %(codes)s.") % {"codes": ", ".join(unmeasured)}
    demo = [Paragraph(_("The students and marks in this file are made up, for a demonstration."), style(9.5, 14, True, red, after=5))] if is_demo_database() else []

    story = [
        Paragraph(_("Program outcomes: results, evidence and actions"), title), *demo,
        Paragraph(escape(_("Prepared on %(day)s. Terms: %(first)s to %(last)s.") % {
            "day": date_format(timezone.localdate(), "j F Y"), "first": terms[0], "last": terms[-1]}), text),
        Paragraph(escape(summary), text),
        Paragraph(_("1. How the outcomes are measured"), heading),
        Paragraph(_(
            "Each exam, homework or project is linked to the learning outcomes of its course, and each learning outcome to the "
            "program outcomes with a level from 1 to 5. A student's score on an outcome is the mean of the linked marks, weighted by these "
            "levels and by the ECTS of the course. The department figure is the mean of all students. Class means are shown only "
            "when at least five students have a score."), text),
        Paragraph(_("2. Results"), heading),
    ]
    wide = 174 - 14 - 25 - 17 * len(terms)
    story.append(table(
        [_("PO"), _("Outcome"), _("Department"), *(str(t) for t in terms)],
        [[Paragraph(row["po"].code, cell_bold), Paragraph(escape(names.get(row["po"].code, "")), cell),
          score(row["mean"]) if row["measured"] else Paragraph(_("not measured"), cell), *(score(c["value"]) for c in row["cells"])] for row in found["rows"]],
        [14, wide, 25, *([17] * len(terms))]))
    story.append(Paragraph(escape(_("3. Evidence, %(term)s") % {"term": newest}), heading))
    for row in found["rows"]:
        po, courses = row["po"], proof.get(row["po"].pk, [])
        top = [Paragraph(escape(f"{po.code} {names.get(po.code, '')}"), small)]
        if po.description and not po.description.startswith("Program outcome "):
            top.append(Paragraph(escape(po.description), text))
        if not courses:
            story.append(KeepTogether([*top, Paragraph(_("No graded work measured this outcome in this term."), text)]))
            continue
        lines = [[
            Paragraph(escape(f"{course['course']} {course['name']}"), cell_bold),
            [Paragraph(escape(_("%(lo)s, level %(level)s: %(text)s") % {"lo": code, "level": level, "text": words}), cell) for code, words, level, _work in course["outcomes"]],
            Paragraph(escape(", ".join(dict.fromkeys(n.replace(" ", "\u00a0") for *_x, work in course["outcomes"] for n in work))), cell), score(course["mean"]),
        ] for course in courses]
        story += [KeepTogether([*top, table([_("Course"), _("Learning outcomes"), _("Measured by"), _("Class mean")], lines, [36, 78, 32, 28])]), Spacer(1, 6)]
    lines = []
    for row in found["below"]:
        action = row["action"]
        who = ", ".join(filter(None, (
            (action.updated_by.first_name or action.updated_by.username) if action.updated_by else "",
            date_format(timezone.localtime(action.updated_at), "j F Y")))) if action else ""
        lines.append([
            Paragraph(row["po"].code, cell_bold),
            Paragraph(escape(action.text).replace("\n", "<br/>") if action else _("No action written yet."), cell),
            Paragraph(escape(who), cell), score(action.score_then if action else None), score(row["mean"]),
        ])
    story.append(KeepTogether([Paragraph(_("4. Actions"), heading), table([_("PO"), _("Action"), _("Decided by"), _("Score then"), _("Score now")], lines, [14, 76, 36, 24, 24])
                 if lines else Paragraph(_("No outcome is below the target, so no action was needed."), text)]))

    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, title=_("Program outcomes: results, evidence and actions"), author="aculator",
                            leftMargin=18 * mm, rightMargin=18 * mm, topMargin=18 * mm, bottomMargin=18 * mm)
    doc.build(story, onFirstPage=_footer, onLaterPages=_footer)
    return buffer.getvalue()
