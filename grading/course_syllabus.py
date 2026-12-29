"""The syllabus page of a course: the instructor's own file and days first, the university's catalogue for the rest.

The catalogue texts of the department's courses are kept in syllabuses.json, so that the pages do not wait for
another server; `manage.py catalogue_syllabuses` reads them again. A new course reads its own when it is set up.
"""

import json
import re
from datetime import date, timedelta
from pathlib import Path

from django.db import transaction
from django.utils.translation import get_language
from django.utils.translation import gettext as _

from . import faculty
from .marksheet import Refused, _name
from .models import Assessment, Course, CourseFile, CourseOffering, CourseSyllabus, LearningOutcome, PlanItem, ScanSheet

SAVED = Path(__file__).with_name("syllabuses.json")


def load_saved():
    """Give the courses that have none their catalogue text."""
    saved = json.loads(SAVED.read_text(encoding="utf-8"))
    for course in Course.objects.filter(code__in=saved, syllabus=None):
        CourseSyllabus.objects.create(course=course, data=saved[course.code])


def _same(one, other):
    return one.casefold().strip() == other.casefold().strip()


def syllabus(offering):
    """Everything the page shows; "sources" says where each part comes from."""
    lang = "tr" if (get_language() or "en").startswith("tr") else "en"
    kept = CourseSyllabus.objects.filter(course=offering.course).first()
    catalogue = kept.data[lang] if kept else {}
    title = catalogue.get("title", "")
    # A course the catalogue knows under another name has other outcomes here: then the catalogue's go together with its weeks.
    renamed = bool(kept) and not _same(kept.data["en"]["title"], offering.course.name) and offering.course.code.startswith("CSE")
    typed = offering.syllabus_text
    lectures = list(offering.plan.filter(kind=PlanItem.Kind.LECTURE))
    work = [a for a in offering.assessments.all() if a.percent is not None]
    work.sort(key=lambda a: (a.held_on is None, str(a.held_on), a.name))
    outcomes = list(offering.learning_outcomes.exclude(description=""))
    own = {"weeks": bool(lectures), "grading": bool(work), "outcomes": bool(outcomes) and (not renamed or bool(typed.get("outcomes")))}
    return {
        "files": list(offering.files.defer("data", "found").filter(kind=CourseFile.Kind.SYLLABUS)),
        "weeks": [{"week": i.week, "date": i.date, "topic": i.title_tr if lang == "tr" and i.title_tr else i.title} for i in lectures]
        if lectures else typed.get("weeks", catalogue.get("weeks", [])),
        "grading": [{"name": a.name, "percent": a.percent, "date": a.held_on} for a in work]
        if work else [{"name": g["name"], "count": g["count"] if g["count"] > 1 else None, "percent": g["percent"]} for g in catalogue.get("grading", [])],
        "outcomes": [lo.description for lo in outcomes] if own["outcomes"] else catalogue.get("outcomes", []),
        "objective": typed.get("objective", catalogue.get("objective", "")), "reading": typed.get("reading", catalogue.get("reading", [])),
        "prerequisite": "" if catalogue.get("prerequisite", "") in ("None", "Yok") else catalogue.get("prerequisite", ""),
        "catalogue": bool(kept), "updated": catalogue.get("updated", ""), "called": title if renamed else "", "own": own, "all_catalogue": not any(own.values()) and not typed,
    }


def editable(offering, shown):
    """What the pencil on each part opens, for the people who teach the course (syllabus.js)."""
    lang = "tr" if (get_language() or "en").startswith("tr") else "en"
    lectures = list(offering.plan.filter(kind=PlanItem.Kind.LECTURE))
    work = sorted(offering.assessments.filter(replaces=None), key=lambda a: (a.held_on is None, str(a.held_on or ""), a.name))
    grading = [{"id": a.pk, "name": a.name, "percent": _plain(a.percent), "date": a.held_on.isoformat() if a.held_on else ""} for a in work]
    if not work:
        for g in shown["grading"]:
            n = min(g.get("count") or 1, 20)
            grading += [{"id": 0, "name": f"{g['name']} {i + 1}" if n > 1 else g["name"], "percent": _plain(round(float(g["percent"]) / n, 2)), "date": ""} for i in range(n)]
    los = list(offering.learning_outcomes.all())
    return {
        "dated": bool(lectures), "objective": shown["objective"], "reading": list(shown["reading"]),
        "weeks": [{"id": i.pk, "text": i.title_tr if lang == "tr" and i.title_tr else i.title, "date": i.date.isoformat()} for i in lectures] or [{"id": 0, "text": w["topic"], "date": ""} for w in shown["weeks"]],
        "grading": grading, "outcomes": [{"id": lo.pk, "code": lo.code, "text": lo.description} for lo in los] or [{"id": 0, "code": "", "text": text} for text in shown["outcomes"]],
    }


def _plain(value):
    return "" if value is None else str(int(value) if float(value).is_integer() else float(value))


def advice(offering):
    """The one thing about the syllabus worth doing next: (title, line, the part to open or a page), or None."""
    work = list(offering.assessments.filter(replaces=None).prefetch_related("lo_weights"))
    if not work:
        return {"title": _("How is it graded?"), "line": _("Add the exams with their shares and their days."), "part": "grading"}
    total = sum(a.percent or 0 for a in work)
    if total != 100:
        return {"title": _("The shares make %(n)s") % {"n": _plain(total)}, "line": _("Together they should be 100."), "part": "grading"}
    if late := next((a for a in work if a.held_on is None), None):
        return {"title": _("%(name)s has no day yet") % {"name": late.name}, "line": _("Give it one, so that your students can plan."), "part": "grading"}
    los = list(offering.learning_outcomes.all())
    if not los:
        return {"title": _("What will they learn?"), "line": _("Write the learning outcomes; the exams are measured against them."), "part": "outcomes"}
    measured = {w.learning_outcome_id for a in work for w in a.lo_weights.all() if w.weight}
    if empty := next((lo for lo in los if lo.pk not in measured), None):
        return {"title": _("Nothing measures %(lo)s yet") % {"lo": empty.code}, "line": _("One question in an exam is enough."), "page": "assessment_weights"}
    return {"title": _("The syllabus is complete"), "line": _("Shares, days and outcomes fit together. Well done."), "part": ""}


# Saving

def save(offering, data):
    part, rows = data.get("part"), data.get("rows")
    if part in ("weeks", "grading", "outcomes", "reading") and not (isinstance(rows, list) and len(rows) <= 80 and all(isinstance(row, dict) for row in rows)):
        raise Refused(_("That could not be saved. Open the page again."))
    with transaction.atomic():
        if part == "objective":
            _type(offering, objective=" ".join(str(data.get("text", "")).split())[:3000])
        elif part == "reading":
            _type(offering, reading=[text for row in rows if (text := " ".join(str(row.get("text", "")).split())[:500])])
        elif part == "weeks":
            _save_weeks(offering, rows)
        elif part == "grading":
            _save_grading(offering, rows)
        elif part == "outcomes":
            _save_outcomes(offering, rows)
        else:
            raise Refused(_("That could not be saved. Open the page again."))


def _type(offering, **values):
    offering.syllabus_text = {**offering.syllabus_text, **values}
    offering.save(update_fields=["syllabus_text"])


def _date(value):
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError):
        raise Refused(_("That is not a date.")) from None


def _save_weeks(offering, rows):
    rows = [(row, text) for row in rows if (text := " ".join(str(row.get("text", "")).split())[:200])]
    lectures = {i.pk: i for i in offering.plan.filter(kind=PlanItem.Kind.LECTURE)}
    if not lectures and not any(row.get("date") for row, _text in rows):
        _type(offering, weeks=[{"week": n, "topic": text} for n, (_row, text) in enumerate(rows, 1)])
        return
    turkish, last, kept = (get_language() or "en").startswith("tr"), None, set()
    for row, text in rows:
        item = lectures.get(row.get("id"))
        day = _date(row.get("date")) or (item.date if item else last + timedelta(days=7) if last else None)
        if day is None:
            raise Refused(_("When is the first week? Give it a day and the others follow."))
        last = day
        if item is None:
            item = PlanItem(offering=offering, kind=PlanItem.Kind.LECTURE, title=text, week=None)
        else:
            kept.add(item.pk)
            shown = item.title_tr if turkish and item.title_tr else item.title
            if shown == text and item.date == day:
                continue
            if shown != text:
                item.title, item.title_tr = (item.title, text) if turkish and item.title_tr else (text, "")
            item.source = None  # an edited day no longer leaves with the file it came from
        item.date = day
        item.save()
    offering.plan.filter(pk__in=set(lectures) - kept).delete()
    for n, item in enumerate(offering.plan.filter(kind=PlanItem.Kind.LECTURE).order_by("date", "pk"), 1):
        if item.week is None:
            PlanItem.objects.filter(pk=item.pk).update(week=n)


def _save_grading(offering, rows):
    there, kept = {a.pk: a for a in offering.assessments.filter(replaces=None)}, set()
    for row in rows:
        if not str(row.get("name", "")).strip():
            continue
        work = there.get(row.get("id")) or Assessment(offering=offering, max_score=100)
        share = None if row.get("percent") in (None, "") else faculty.number(row["percent"])
        if row.get("percent") not in (None, "") and (share is None or not 0 <= share <= 100):
            raise Refused(_("The share of the course is from 0 to 100."))
        before, day = work.held_on, _date(row.get("date"))
        work.name, work.percent, work.held_on = _name(offering, row["name"], work if work.pk else None), share, day
        work.save()
        kept.add(work.pk)
        if before and day and before != day:  # the same day on the calendar, when there is no doubt which one it is
            same = list(offering.plan.filter(date=before).exclude(kind=PlanItem.Kind.LECTURE)[:2])
            if len(same) == 1:
                PlanItem.objects.filter(pk=same[0].pk).update(date=day)
    for work in (a for pk, a in there.items() if pk not in kept):
        if work.grades.exists() or ScanSheet.objects.filter(session__assessment=work).exists():
            raise Refused(_("%(name)s has marks, so it stays. You can rename it or change its share.") % {"name": work.name})
        work.delete()


def _save_outcomes(offering, rows):
    there, kept = {lo.pk: lo for lo in offering.learning_outcomes.all()}, set()
    top = max([int(m[1]) for lo in there.values() if (m := re.fullmatch(r"LO(\d+)", lo.code))], default=0)
    for row in rows:
        text = " ".join(str(row.get("text", "")).split())[:1000]
        if not text:
            continue
        lo = there.get(row.get("id"))
        if lo is None:
            top += 1  # a code is never used again for something else
            lo = LearningOutcome(offering=offering, code=f"LO{top}")
        lo.description = text
        lo.save()
        kept.add(lo.pk)
    for lo in (lo for pk, lo in there.items() if pk not in kept):
        weight = lo.assessment_weights.select_related("assessment").first()
        if weight:
            raise Refused(_("%(name)s measures %(lo)s. Take it out of there first.") % {"name": weight.assessment.name, "lo": lo.code})
        lo.delete()
    _type(offering, outcomes=True)


def facts(offerings):
    """The parts of the syllabuses the assistant does not know from the calendar or the marks (agent.py)."""
    kept = {s.course_id: s.data["en"] for s in CourseSyllabus.objects.filter(course__in=[o.course_id for o in offerings])}
    return {o.course.code: {key: kept[o.course_id].get(key) for key in ("objective", "prerequisite", "reading", "outcomes")}
            for o in offerings if o.course_id in kept}


def department_syllabuses():
    """Every course of the term that is running, and whether anything is known of its syllabus."""
    newest = CourseOffering.objects.filter(plan__isnull=False).order_by("-plan__date").values_list("term", flat=True).first()
    offerings = CourseOffering.objects.filter(term=newest).select_related("course").order_by("course__code") if newest else []
    kept = set(CourseSyllabus.objects.values_list("course_id", flat=True))
    filed = set(CourseFile.objects.filter(kind=CourseFile.Kind.SYLLABUS).values_list("offering_id", flat=True))
    return [{"offering": o, "known": o.course_id in kept or o.pk in filed} for o in offerings]
