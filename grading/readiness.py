"""Is the department ready for an accreditation visit? What is there, what is missing and who can put it right.

Everything is computed from the same tables as the department page (department.py), with no student in it. The words
about MÜDEK's own rules are in mudek.py. Ada gets the same facts (agent.department_facts), so she and the page agree.
"""

from collections import defaultdict
from decimal import Decimal

from django.db import connection
from django.db.models import Prefetch
from django.urls import reverse
from django.utils.formats import date_format, number_format
from django.utils.translation import gettext as _
from django.utils.translation import ngettext

from aculator_engine import display

from .course_syllabus import department_syllabuses
from .department import overview
from .graduates import graduates
from .late_marks import late_marks
from .models import Assessment, AssessmentLOWeight, CourseOffering, HeadRequest, LearningOutcome, LOPOWeight
from .parts import outcomes as split_outcomes
from .ring import outcome_names
from .services import DEPARTMENT_MIN_STUDENTS
from .target import po_target
from .weak_po import current_term


def _code(offering):
    return offering.course.code


def _teachers(offering):
    return list(offering.instructors.all())


def coverage(terms):
    """{PO id: [{"offering", "mean", "students"}]}: every course that measured the outcome in these terms, by its latest class."""
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT c.program_outcome_id, c.offering_id, avg(c.score), count(*)
            FROM course_po_scores c JOIN grading_courseoffering o ON o.id = c.offering_id
            WHERE o.term_id = ANY(%s)
            GROUP BY 1, 2 HAVING count(*) >= %s
            """,
            [[term.pk for term in terms], DEPARTMENT_MIN_STUDENTS],
        )
        rows = cursor.fetchall()
    offerings = CourseOffering.objects.select_related("course", "term").prefetch_related("instructors").in_bulk({row[1] for row in rows})
    order, latest = {term.pk: i for i, term in enumerate(terms)}, defaultdict(dict)
    for po, offering_id, mean, students in rows:
        offering = offerings[offering_id]
        there = latest[po].get(offering.course_id)
        if there is None or order[offering.term_id] > order[there["offering"].term_id]:
            latest[po][offering.course_id] = {"offering": offering, "mean": mean, "students": students}
    return {po: sorted(courses.values(), key=lambda c: _code(c["offering"])) for po, courses in latest.items()}


def _mean(courses):
    return display(sum((c["mean"] for c in courses), Decimal(0)) / len(courses)) if courses else None


def supports(rows, covered):
    """What stands behind each outcome, for the page to take courses away from (mudek.js)."""
    return [{"code": row["po"].code, "name": row["name"], "courses": [{"code": _code(c["offering"]), "name": c["offering"].course.name, "mean": round(float(c["mean"]), 2)}
                                                                     for c in covered.get(row["po"].pk, [])]} for row in rows]


def trail(rows, covered):
    """From an outcome to the course, its learning outcomes, the exams and their questions, for the latest class of every course."""
    ids = {c["offering"].pk for courses in covered.values() for c in courses}
    levels, by_lo = defaultdict(dict), defaultdict(list)
    for weight in LOPOWeight.objects.filter(learning_outcome__offering__in=ids, weight__gt=0).select_related("component", "learning_outcome"):
        key, lo = (weight.component.program_outcome_id, weight.learning_outcome.offering_id), weight.learning_outcome
        levels[key][lo] = max(levels[key].get(lo, 0), weight.weight)
    for weight in (AssessmentLOWeight.objects.filter(assessment__offering__in=ids, weight__gt=0, assessment__grades__isnull=False).distinct()
                   .select_related("assessment").order_by("assessment__held_on", "assessment__name")):
        by_lo[weight.learning_outcome_id].append(weight.assessment)
    out = []
    for row in rows:
        courses = []
        for c in covered.get(row["po"].pk, []):
            offering, los = c["offering"], []
            for lo, level in sorted(levels[row["po"].pk, offering.pk].items(), key=lambda x: x[0].code):
                works = [{"name": a.name, "questions": [q["name"] for q in a.questions if q["los"].get(lo.code)]} for a in by_lo[lo.pk]]
                if works:
                    los.append({"code": lo.code, "text": lo.description, "level": level, "works": works})
            courses.append({"offering": offering, "mean": display(c["mean"]), "low": display(c["mean"]) < Decimal(po_target()), "students": c["students"], "los": los})
        out.append({**row, "courses": courses})
    return out


def _gap(text, offering=None, url="", do="", kind=""):
    return {"text": text, "offering": offering, "who": [t.first_name or t.username for t in _teachers(offering)] if offering else [],
            "url": url, "do": do, "kind": kind}


def _fix(user, offering, kind, url, do, text=""):
    """The head puts right what is in a course of their own; the rest goes in the message to its instructor."""
    teachers = _teachers(offering)
    if teachers and user not in teachers:
        url, do = f"#letter-{teachers[0].pk}", _("Write to %(name)s") % {"name": teachers[0].first_name or teachers[0].username}
    elif not teachers:
        url = do = ""
    return _gap(text or _code(offering), offering, url, do, kind)


def _check(key, title, gaps, good, bad, whole=None):
    return {"key": key, "title": title, "ready": not gaps, "gaps": gaps, "said": good if not gaps else bad, "count": len(gaps), "whole": whole}


def checks(user, rows, covered, target):
    """What a visit needs, in the order the evidence is made: outcomes, links, marks, results, actions."""
    term = current_term()
    offerings = list(CourseOffering.objects.filter(term=term).select_related("course", "term").order_by("course__code").prefetch_related(
        "instructors", Prefetch("learning_outcomes", LearningOutcome.objects.prefetch_related("po_weights")),
        Prefetch("assessments", Assessment.objects.filter(replaces=None).prefetch_related("lo_weights")))) if term else []
    codes = lambda gaps: ", ".join(dict.fromkeys(_code(g["offering"]) for g in gaps))
    pos = lambda gaps: ", ".join(g["text"] for g in gaps)

    bare = [_gap(f"{row['po'].code} {row['name']}".strip(), url=f"#ask-{row['po'].code}", do=_("See the question")) for row in rows if not covered.get(row["po"].pk)]
    thin = [_gap(f"{row['po'].code} {row['name']}" + (f", {_code(c[0]['offering'])}" if c else ""), c[0]["offering"] if c else None)
            for row in rows if covered.get(row["po"].pk) and len(c := [c for c in covered[row["po"].pk] if not c["offering"].course.is_elective]) < 2]
    no_los = [_fix(user, o, "outcomes", reverse("course_syllabus", args=[o.pk]), _("Open its syllabus")) for o in offerings if not o.learning_outcomes.all()]
    no_links = [_fix(user, o, "links", reverse("mark_sheet", args=[o.pk]), _("Open its mark sheet")) for o in offerings
                if (los := list(o.learning_outcomes.all())) and (not all(lo.po_weights.all() for lo in los) or not o.assessments.all() or not all(a.lo_weights.all() for a in o.assessments.all()))]
    late = [_gap(f"{row['course'].code} {row['work'].name}", row["work"].offering, f"{reverse('home')}?view=skills#late-marks", _("See the late marks"), "marks")
            for row in late_marks(user)]
    unknown = [_fix(user, s["offering"], "syllabus", reverse("course_syllabus", args=[s["offering"].pk]), _("Open its syllabus"))
               for s in department_syllabuses() if not s["known"]]
    nobody = [_gap(_code(o), o) for o in offerings if not _teachers(o)]
    silent = [_gap(f"{row['po'].code} {row['name']}".strip(), url=f"{reverse('home')}?view=skills#action-{row['po'].code}", do=_("Write what will be done")) for row in rows if row["below"] and not row["action"]]
    n = len(offerings)
    return [
        _check("measured", _("Every program outcome is measured"), bare, _("All %(n)s outcomes have results from a course.") % {"n": len(rows)},
               _("No course measures %(what)s.") % {"what": pos(bare)}, len(rows)),
        _check("actions", _("Something is being done about every low outcome"), silent, _("Every outcome below %(target)s has an action.") % {"target": target},
               _("Below %(target)s and nothing written yet: %(what)s.") % {"target": target, "what": pos(silent)}),
        _check("outcomes", _("Every course has learning outcomes"), no_los, _("All %(n)s courses of this term have them.") % {"n": n},
               _("Without learning outcomes: %(what)s.") % {"what": codes(no_los)}, n),
        _check("links", _("The exams say what they measure"), no_links, _("Exams, learning outcomes and program outcomes are linked in every course that has outcomes."),
               _("Not linked yet: %(what)s.") % {"what": codes(no_links)}, n),
        _check("marks", _("The marks are in"), late, _("No exam or homework is waiting for its marks."),
               ngettext("%(n)s piece of work has no marks yet: %(what)s.", "%(n)s pieces of work have no marks yet: %(what)s.", len(late)) % {"n": len(late), "what": pos(late)}),
        _check("syllabus", _("Every course has its syllabus here"), unknown, _("The syllabus of every course is here."),
               _("No syllabus: %(what)s.") % {"what": codes(unknown)}, n),
        _check("teachers", _("Every course has its instructor on record"), nobody, _("Every course names its instructor."),
               _("Nobody is recorded for %(what)s.") % {"what": codes(nobody)}, n),
        _check("sources", _("No outcome rests on one required course"), thin, _("Every measured outcome has at least two required courses behind it."),
               _("Fewer than two required courses: %(what)s.") % {"what": pos(thin)}),
    ]


def loop(rows, terms):
    """The written actions with the score of that day beside the score now."""
    out = []
    for row in rows:
        if action := row["action"]:
            then, now = action.score_then, row["mean"]
            moved = None if then is None or now is None else now - then
            out.append({"row": row, "action": action, "by_term": [(term, cell["value"], cell["below"]) for term, cell in zip(terms, row["cells"], strict=True) if cell["value"] is not None], "then": then, "now": now, "moved": moved,
                        "said": _("The score of that day was not kept, so there is nothing to compare with.") if moved is None
                        else _("No new result since then.") if not moved
                        else (_("Up by %(n)s.") if moved > 0 else _("Down by %(n)s.")) % {"n": number_format(abs(moved), 1)}})
    return out


ASKS = {  # kind of gap: the line in the message to the instructor
    "marks": lambda what: _("The marks of %(what)s are not in yet.") % {"what": what},
    "outcomes": lambda what: _("%(what)s has no learning outcomes yet. Uploading the syllabus on your calendar brings them.") % {"what": what},
    "links": lambda what: _("In %(what)s some exams or learning outcomes are not linked yet. You can link them on the mark sheet.") % {"what": what},
    "syllabus": lambda what: _("The syllabus of %(what)s is not here yet.") % {"what": what},
}


def letters(user, found):
    """One message for every instructor with something missing, in the order of the checks: [{"to", "name", "text", "sent"}]."""
    people = {}
    for check in found:
        for gap in check["gaps"]:
            if gap["kind"] in ASKS:
                for teacher in _teachers(gap["offering"]):
                    if teacher != user:
                        lines = people.setdefault(teacher, defaultdict(list))[gap["kind"]]
                        lines += [gap["text"]] if gap["text"] not in lines else []
    sent = {r.to_id: r for r in HeadRequest.objects.filter(to__in=people, done_at=None)}
    out = []
    for teacher, kinds in sorted(people.items(), key=lambda x: x[0].first_name or x[0].username):
        name = teacher.first_name or teacher.username
        body = [ASKS[kind](_(" and ").join([", ".join(what[:-1]), what[-1]]) if len(what) > 1 else what[0]) for kind, what in kinds.items()]
        out.append({"to": teacher, "name": name, "sent": sent.get(teacher.pk), "n": sum(map(len, kinds.values())),
                    "text": "\n".join([_("Hello %(name)s,") % {"name": name}, _("we are getting ready for the accreditation visit.") + " " + " ".join(body), _("Could you complete this by the end of the term? Thank you.")])})
    return out


def readiness(user):
    """Everything the page shows."""
    found = overview()
    names = outcome_names()
    for row in found["rows"]:
        row["name"] = names.get(row["po"].code, "")
    covered = coverage(found["terms"])
    listed = checks(user, found["rows"], covered, found["target"])
    open_ = [c for c in listed if not c["ready"]]
    return {"rows": found["rows"], "terms": found["terms"], "target": found["target"], "covered": covered, "checks": listed, "open": open_,
            "ready": len(listed) - len(open_), "loop": loop(found["rows"], found["terms"]), "letters": letters(user, listed),
            "split": split_outcomes(found["rows"]), "class_of": graduates()}


def facts(user, found=None):
    """The same for Ada, without the name of an instructor."""
    found = found or readiness(user)
    return {
        "ready_checks": [c["title"] for c in found["checks"] if c["ready"]],
        "missing_most_important_first": [{"check": c["title"], "what": c["said"]} for c in found["open"]],
        "actions": [{"outcome": x["row"]["po"].code, "action": x["action"].text[:400], "written": date_format(x["action"].updated_at, "Y-m-d"),
                     "score_then": None if x["then"] is None else float(x["then"]), "score_now": None if x["now"] is None else float(x["now"])} for x in found["loop"]],
        "courses_behind_each_outcome": {row["po"].code: {_code(c["offering"]): float(display(c["mean"])) for c in found["covered"].get(row["po"].pk, [])} for row in found["rows"]},
        "terms": [str(term) for term in found["terms"]],
        "parts_with_their_means": {o["po"].code: {f"{p['code']} {p['text']}": None if p["mean"] is None else float(p["mean"]) for p in o["parts"]} if o["split"]
                                   else "scored as a whole, the head can split it on the MÜDEK page" for o in found["split"]},
        "graduating_class": {
            "year": found["class_of"]["year"], "list": "saved by the head" if found["class_of"]["saved"] else "only suggested by aculator, the head has to check and save it",
            "students": len(found["class_of"]["students"]), "with_a_result_for_every_part": found["class_of"].get("complete", 0),
            "reached_the_target_in_every_part": {o["po"].code: o["reached"] for o in found["class_of"]["outcomes"]},
        },
    }
