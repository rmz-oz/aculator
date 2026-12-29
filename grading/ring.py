"""The ring of skills on the student's and the instructor's first page.

A PO score is a sum over the grades that fed it, percentage times share (explain.py).
The page gets those shares, so moving a grade there gives the same number the
server would. For a class the shares are those of a student with every grade.
"""

from collections import defaultdict
from decimal import Decimal

from django.db.models import Count
from django.urls import reverse
from django.utils.formats import number_format
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy, ngettext

from .access import report_offerings
from .explain import explain_all
from .models import Enrollment, Grade, ProgramOutcome
from .services import (
    MIN_ASSESSMENTS_FOR_SCORE,
    attempt_order,
    department_po_scores,
    display,
    scores_with_evidence_by_enrollment,
    student_po_scores,
)
from .target import po_target

# The eleven outcomes of the Computer Engineering programme in short words, for
# a database whose outcomes have no description of their own.
SHORT_NAMES = {
    "PO1": gettext_lazy("Core knowledge"),
    "PO2": gettext_lazy("Problem solving"),
    "PO3": gettext_lazy("Design"),
    "PO4": gettext_lazy("Modern tools"),
    "PO5": gettext_lazy("Experiments and data"),
    "PO6": gettext_lazy("Teamwork"),
    "PO7": gettext_lazy("Communication"),
    "PO8": gettext_lazy("Lifelong learning"),
    "PO9": gettext_lazy("Ethics"),
    "PO10": gettext_lazy("Project management"),
    "PO11": gettext_lazy("Effect on society"),
}
# What each one asks of a graduate, from its parts (parts.py).
FULL_TEXTS = {
    "PO1": gettext_lazy("Know mathematics, science and engineering, and apply them to complex problems."),
    "PO2": gettext_lazy("Identify, formulate, analyse and solve engineering problems."),
    "PO3": gettext_lazy("Design a system that meets its requirements under realistic constraints."),
    "PO4": gettext_lazy("Select and use modern techniques and tools."),
    "PO5": gettext_lazy("Design and run experiments, analyse and interpret data."),
    "PO6": gettext_lazy("Work alone, and in teams within the discipline and across disciplines."),
    "PO7": gettext_lazy("Communicate well, in speech and in writing."),
    "PO8": gettext_lazy("Learn independently and adapt to new technology."),
    "PO9": gettext_lazy("Act ethically and take professional responsibility."),
    "PO10": gettext_lazy("Manage projects, risk and change, and know entrepreneurship."),
    "PO11": gettext_lazy("Know the effects of engineering on health, safety and the environment, and its legal side."),
}
MIN_MEASURED = 3  # fewer slices than this do not make a ring
TERMS_BACK = 4


def outcome_names():
    """{"PO1": "Core knowledge"}, for pages that show codes."""
    return dict(_outcomes())


def outcome_texts():
    """[(code, text)]: the description of every program outcome in full, or our own words where it has none."""
    texts = dict(ProgramOutcome.objects.values_list("code", "description"))
    return [(code, texts[code] if texts[code] and not texts[code].startswith("Program outcome ") else f"{name}. {FULL_TEXTS[code]}" if code in FULL_TEXTS else name)
            for code, name in _outcomes()]


def _outcomes():
    """[(code, short name)] of every program outcome, PO2 before PO10."""
    def name(po):
        if not po.description or po.description.startswith("Program outcome "):
            return str(SHORT_NAMES.get(po.code, po.code))
        return po.description if len(po.description) <= 32 else po.description[:31].rsplit(" ", 1)[0] + "…"

    def order(code):
        digits = "".join(c for c in code if c.isdigit())
        return int(digits or 0), code

    return sorted(((po.code, name(po)) for po in ProgramOutcome.objects.all()), key=lambda pair: order(pair[0]))


def _slice(code, name, score, parts, thin=False, **more):
    shown = None if score is None or thin else float(display(score))
    return {"code": code, "name": name, "score": shown, "exact": None if shown is None else float(score),
            "thin": thin, "parts": [] if shown is None else parts, **more}


def _finish(who, slices, **more):
    if sum(s["score"] is not None for s in slices) < MIN_MEASURED:
        return None
    return {"who": who, "target": float(po_target()), "pos": slices, **more}


def student_ring(student, explanations=None, department=None, own=None):
    """The student's own scores over all their courses, or None with too few of them."""
    explanations = explain_all(student) if explanations is None else explanations
    department = department_po_scores() if department is None else department
    # The score as every other page shows it; the explanation can differ in the last rounded digit.
    own = student_po_scores(student) if own is None else own
    slices = []
    for code, name in _outcomes():
        found = explanations.get(code)
        parts = [
            {"id": f"{part.key[1]}-{part.key[2]}", "name": f"{part.course} {part.label}",
             "score": float(part.score), "share": float(part.share)}
            for part in found.grades
        ] if found else []
        mean = display(department.get(code))
        slices.append(_slice(
            code, name, own.get(code) if found else None, parts,
            thin=bool(found) and len(found.grades) < MIN_ASSESSMENTS_FOR_SCORE,
            department=None if mean is None else float(mean),
            url=reverse("po_detail", args=[student.pk, code]) if found else "",
        ))
    return _finish("student", slices)


def _class_shares(offering, enrollments):
    """{PO code: [(assessment id, name, share)]} of one course, from a student with all its grades."""
    by_grades = Enrollment.objects.filter(pk__in=[e.pk for e in enrollments]).annotate(n=Count("grades")).order_by("-n", "pk")
    for enrollment in by_grades.select_related("student")[:5]:
        found = explain_all(enrollment.student, Enrollment.objects.filter(pk=enrollment.pk))
        if found:
            return {code: [(part.key[2], part.label, part.share) for part in e.grades] for code, e in found.items()}
    return {}


def class_ring(user):
    """The instructor's classes in the newest term with enough graded work, or None."""
    terms = defaultdict(list)
    for offering in report_offerings(user).filter(instructors=user).select_related("course", "term"):
        terms[offering.term].append(offering)
    for term in sorted(terms, key=lambda t: attempt_order(terms[t][0]), reverse=True)[:TERMS_BACK]:
        ring = _term_ring(term, terms[term])
        if ring:
            return ring
    return None


def class_note(user):
    """What Ada says to an instructor whose classes have too few measured skills for a ring, or None without a course."""
    offerings = list(report_offerings(user).filter(instructors=user).select_related("course", "term"))
    if not offerings:
        return None
    newest = max((o.term for o in offerings), key=lambda term: max(attempt_order(o) for o in offerings if o.term == term))
    offerings = sorted((o for o in offerings if o.term == newest), key=lambda o: o.course.code)
    measured = [s for s in class_slices(offerings) if s["score"] is not None]
    unmarked = [o.course.code for o in offerings if not Grade.objects.filter(assessment__offering=o).exists()]
    lines = [_("{name} is {score} in your class.").format(name=s["name"], score=number_format(s["score"], 1)) for s in sorted(measured, key=lambda s: -s["score"])]
    if unmarked:
        lines.append(ngettext("%(codes)s has no marks yet.", "%(codes)s have no marks yet.", len(unmarked)) % {"codes": ", ".join(unmarked)})
    lines.append(_("I draw the ring of skills when {n} of them are measured.").format(n=MIN_MEASURED))
    return lines


def _term_ring(term, offerings):
    return _finish("class", class_slices(offerings), term=str(term))


def class_slices(offerings):
    target = Decimal(po_target())
    scores, evidence, parts = defaultdict(list), defaultdict(int), defaultdict(list)
    for offering in sorted(offerings, key=lambda o: o.course.code):
        enrollments = list(offering.enrollments.all())
        taught = defaultdict(int)
        for _los, pos, _lo_counts, po_counts in scores_with_evidence_by_enrollment(enrollments).values():
            for code, score in pos.items():
                scores[code].append(score)
                taught[code] += 1
                evidence[code] = max(evidence[code], po_counts.get(code, 0))
        means = _assessment_means(offering)
        for code, shares in _class_shares(offering, enrollments).items():
            for assessment_id, label, share in shares:
                if assessment_id in means:
                    parts[code].append((offering, assessment_id, label, share * taught[code], means[assessment_id]))
    slices = []
    for code, name in _outcomes():
        values = scores.get(code, [])
        slices.append(_slice(
            code, name, sum(values) / len(values) if values else None,
            [{"id": str(pk), "name": f"{offering.course.code} {label}", "score": float(mean),
              "share": float(weight / len(values)), "url": reverse("course_report", args=[offering.pk])}
             for offering, pk, label, weight, mean in parts[code]],
            thin=bool(values) and evidence[code] < MIN_ASSESSMENTS_FOR_SCORE,
            students=len(values), below=sum(display(v) < target for v in values),
        ))
    return slices


def _assessment_means(offering):
    totals = defaultdict(list)
    for assessment in offering.assessments.prefetch_related("grades"):
        for grade in assessment.grades.all():
            totals[assessment.pk].append(grade.score / assessment.max_score * 100)
    return {pk: sum(values) / len(values) for pk, values in totals.items()}


def words(who, name=""):
    """What the calculator says; ring.js fills in the braces."""
    mine = who == "student"
    return {
        "ring": _("Skills"),
        "none": _("Not measured yet"),
        "thin": _("Only one grade so far"),
        "next": _("Next"),
        "again": _("From the start"),
        "whatif": _("What if?"),
        "real": _("Back to the real scores"),
        "computed": _("How it was computed"),
        "report": _("Class report"),
        "sum": _("Your strongest skill is {best}, {high}.") if mine else _("The class is strongest in {best}, {high}."),
        "sum_weak": _("The one to work on is {weak}, {low}.") if mine else _("It needs most help with {weak}, {low}."),
        "best": _("Strongest: {name}"),
        "best_text": _("Most of it comes from {part}: {score}."),
        "weak": _("Weakest: {name}"),
        "gap": _("{gap} points below the target of {target}."),
        "met": _("The target of {target} is met."),
        "below": _("{below} of {students} students are below {target}."),
        "why": _("What pulls it down"),
        "why_text": _("{part} is {score}. That is what lowers {name} the most."),
        "why_even": _("{part} is the lowest, {score}, but the others are close to it."),
        "what": _("What would have been enough"),
        "what_text": _("With {to} in {part} instead of {score}, {name} would be {value}."),
        "slide": _("Move a grade and see what it does.") if mine else _("Move a class mean and see what it does."),
        "department": _("The department mean is {department}."),
        "count": _("{low} of {all} skills are below {target}."),
        "all_met": _("Every measured skill is on target."),
        "unknown": _("We are only calculators. Ask us about a skill, a course or a score."),
        "thinking": _("We are thinking."),
        "hello": _("Hello {name}").replace("{name}", name),
        "title": _("Hello, {name}").replace("{name}", name), "pick": _("Pick one"),
        "found": _("Found it"), "hmm": _("Let me think"), "ask_me": _("Ask Ada"),
        "hints": [_("Which skill is my weakest?"), _("Why is it low?"), _("How many are below the target?")] if mine
        else [_("Where is my class weakest?"), _("Why is it low?"), _("How many are below the target?")],
    }
