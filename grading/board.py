"""The month calendar on the first page: days, courses, files, marks and what is waiting to be done.

Everything the page draws comes from here as one dictionary, and again after every change.
"""

import re
from datetime import timedelta
from decimal import Decimal

from django.db.models import Count, Max
from django.urls import reverse
from django.utils import timezone
from django.utils.formats import date_format
from django.utils.translation import get_language, ngettext
from django.utils.translation import gettext as _

from . import cover, plan
from .access import HEAD, STUDENT, grade_entry_offerings, role_of
from .demo import DEMO_STUDENT
from .department import overview
from .late_marks import late_marks
from .models import CourseFile, Enrollment, Grade, HeadRequest, MarkReminder, PlanItem, ScanSheet

HOMEWORK = re.compile("assignment|homework|project|attendance|quiz|lab|ödev|proje|devam", re.IGNORECASE)  # no cover page
SOON = 7  # days ahead that count as a reminder
EXAMS_SOON = 15  # and for an exam, once it is study week


def board(user, today=None):
    """The user's calendar, or None without courses this term.

    The head sees the homework and exams of every course, and works in the courses they teach like any instructor."""
    today = today or timezone.localdate()
    offerings = list(plan.current_offerings(user, today).order_by("course__code"))
    role = role_of(user)
    if not offerings or role is None:
        return None
    taught = set() if role == STUDENT else set(grade_entry_offerings(user).values_list("pk", flat=True))
    own = [offering for offering in offerings if role != HEAD or offering.pk in taught]
    teaches = role != STUDENT and bool(own)
    now = plan.period(offerings[0].term, today)
    days = PlanItem.objects.filter(offering__in=offerings)
    items = [_item(item) for item in days.select_related("offering__course")
             if role != HEAD or item.offering_id in taught or item.kind != PlanItem.Kind.LECTURE]
    last = PlanItem.objects.filter(offering__term=offerings[0].term).aggregate(Max("date"))["date__max"]
    courses = [_course(offering, user, teaches, items) if offering in own else _other(offering) for offering in offerings]
    mine = [course for course in courses if course["own"]]
    return {
        "today": today.isoformat(),
        "start": (today - timedelta(days=today.weekday() + 7 * (plan.week_of(offerings[0].term, today) - 1))).isoformat(),
        "weeks": plan.week_of(offerings[0].term, last),
        "teaches": teaches,
        "head": role == HEAD,
        "period": _period(now),
        "name": user.first_name,
        "about": _somebody(own, mine) if teaches else "",
        "items": items,
        "courses": courses,
        "tasks": _tasks(user, own, courses, items, teaches, today, now, _for_the_head(user, today) if role == HEAD else ()),
    }


def _period(now):
    if now is None:
        return ""
    day = {"day": date_format(now[1], "j F")}
    return _("This is study week, the finals start on %(day)s.") % day if now[0] == "study" else _("The finals are on, the last one is on %(day)s.") % day


def _somebody(offerings, courses):
    """The first name in the example question about a student: the student of the demo, or the best of the class."""
    demo = Enrollment.objects.filter(offering__in=offerings, student__username=DEMO_STUDENT).values_list("student__first_name", flat=True).first()
    return demo or next((c["students"][0]["name"].split()[0] for c in courses if c["students"]), "")


def _item(item):
    title = item.title_tr if get_language().startswith("tr") and item.title_tr else item.title
    return {"id": item.pk, "course": item.offering_id, "kind": item.kind, "week": item.week, "date": item.date.isoformat(),
            "title": title, "given": item.given_on.isoformat() if item.given_on else ""}


def percent(grade):
    return float(grade.score / grade.assessment.max_score * 100)


def standing(marks):
    """The mean so far, weighted by each part's share of the course grade; None without marks."""
    if not marks:
        return None
    weights = [float(share) if share is not None else None for share, _mark in marks]
    if None in weights or not sum(weights):
        weights = [1] * len(marks)
    return round(sum(w * mark for w, (_s, mark) in zip(weights, marks, strict=True)) / sum(weights), 1)


def class_marks(offering):
    """{enrollment id: {assessment id: percent}} of one course."""
    marks = {}
    for grade in Grade.objects.filter(enrollment__offering=offering).select_related("assessment"):
        marks.setdefault(grade.enrollment_id, {})[grade.assessment_id] = percent(grade)
    return marks


def _name(offering, own):
    code = offering.course.code
    return {"id": offering.pk, "syllabus": reverse("course_syllabus", args=[offering.pk]), "code": f"{code[:3]} {code[3:]}", "short": code[3:], "name": offering.course.name, "own": own}


def _other(offering):
    """A course of the department that the head does not teach: its days are on the calendar, its work is not theirs."""
    return {**_name(offering, False), "planned": True, "files": [], "work": [], "students": []}


def _for_the_head(user, today):
    """What the head answers for: outcomes below the target and courses that are late with their marks."""
    late = sum(not row["own"] for row in late_marks(user, today))
    text = ngettext("%(n)s piece of work in the department has no marks yet", "%(n)s pieces of work in the department have no marks yet", late) % {"n": late}
    return (*_low_outcomes(), *([{"at": 0.56, "do": "page", "url": f'{reverse("home")}?view=skills#late-marks', "text": text}] if late else []))


def _low_outcomes():
    found = overview()
    low = sum(row["below"] for row in found["rows"])
    if not low:
        return ()
    text = ngettext("%(n)s program outcome is below %(target)s", "%(n)s program outcomes are below %(target)s", low) % {"n": low, "target": found["target"]}
    return ({"at": 0.55, "do": "page", "url": f'{reverse("home")}?view=skills', "text": text},)


def _course(offering, user, teaches, items):
    files = offering.files.defer("data", "found").annotate(brought=Count("days"))
    work = list(offering.assessments.all())
    found = {
        **_name(offering, True),
        "planned": any(item["course"] == offering.pk for item in items),
        "files": [{"id": f.pk, "name": f.name, "kind": f.kind, "days": f.brought, "url": reverse("course_file", args=[f.pk])}
                  for f in files if teaches or f.kind != CourseFile.Kind.SOLUTION],
    }
    marks = class_marks(offering)
    # In the order they happened; what has no day yet comes last.
    work.sort(key=lambda a: (a.held_on is None, a.held_on or timezone.localdate(), a.name))
    if not teaches:
        seat = offering.enrollments.filter(student=user).values_list("pk", flat=True).first()
        own = marks.get(seat, {})
        found["marks"] = [{"name": a.name, "value": round(own[a.pk], 1)} for a in work if a.pk in own]
        found["mean"] = standing([(a.percent, own[a.pk]) for a in work if a.pk in own])
        return found
    graded = [a for a in work if any(a.pk in own for own in marks.values())]
    rows = []
    for seat in offering.enrollments.select_related("student"):
        own = marks.get(seat.pk, {})
        rows.append({
            "name": seat.student.get_full_name() or seat.student.username,
            "url": f'{reverse("student_profile", args=[seat.student_id])}?from={offering.pk}',
            "marks": [round(own[a.pk], 1) if a.pk in own else None for a in graded],
            "mean": standing([(a.percent, own[a.pk]) for a in graded if a.pk in own]),
        })
    rows.sort(key=lambda row: (row["mean"] is None, -(row["mean"] or 0), row["name"]))
    found.update({
        "work": [{"id": a.pk, "name": a.name, "graded": a in graded, "exam": bool(a.questions) or not HOMEWORK.search(a.name), "held": a.held_on.isoformat() if a.held_on else "",
                  "url": reverse("grade_import", args=[a.pk]), "scan": reverse("scan_start", args=[a.pk])} for a in work],
        "graded": [a.name for a in graded], "students": rows,
        "report": reverse("course_report", args=[offering.pk]), "book": reverse("mark_sheet", args=[offering.pk]),
    })
    return found


def _tasks(user, offerings, courses, items, teaches, today, now=None, more=()):
    """What to know or do now, most urgent first. Each opens the place where it is done."""
    tasks = list(more)
    by_id = {c["id"]: c for c in courses if c["own"]}  # another instructor's exam is not the head's to do
    for item in items:
        day = _day(item["date"])
        left = (day - today).days
        if item["course"] not in by_id:
            continue
        if item["kind"] == PlanItem.Kind.LECTURE or not 0 <= left <= (EXAMS_SOON if now and item["kind"] == PlanItem.Kind.EXAM else SOON):
            continue
        when = {0: _("Today"), 1: _("Tomorrow")}.get(left, date_format(day, "j F l"))
        tasks.append({"at": left, "do": "day", "date": item["date"],
                      "text": _("%(when)s: %(course)s, %(title)s") % {"when": when, "course": by_id[item["course"]]["code"], "title": item["title"]}})
    if teaches:
        for ask in HeadRequest.objects.filter(to=user, done_at=None).select_related("sent_by"):
            who = (ask.sent_by.first_name or ask.sent_by.username) if ask.sent_by else _("The head of department")
            tasks.append({"at": 0.05, "do": "note", "url": reverse("request_done", args=[ask.pk]), "title": _("%(name)s wrote to you") % {"name": who}, "lines": ask.text.splitlines(),
                          "text": _("%(name)s asks for something before the accreditation visit") % {"name": who}})
        read = dict(ScanSheet.objects.filter(session__assessment__offering__in=offerings)
                    .values_list("session__assessment").annotate(n=Count("pk")))
        asked = {r.assessment_id: r for r in MarkReminder.objects.filter(assessment__offering__in=offerings).select_related("sent_by")}
        bare = [course for course in courses if not course["planned"]]
        if bare:
            text = (_("%(course)s has no weekly plan. Upload its syllabus") if len(bare) == 1 else _("No weekly plan yet: %(course)s. Upload a syllabus"))
            tasks.append({"at": 0.5, "do": "upload", "course": bare[0]["id"], "text": text % {"course": ", ".join(c["code"] for c in bare)}})
        for course in courses:
            for work in course["work"]:
                if work["graded"] or not work["held"] or _day(work["held"]) >= today:
                    continue
                if not course["students"] and not (cover.enabled() and work["exam"]):  # papers can be read before the class list is here
                    continue
                values = {"course": course["code"], "title": work["name"], "day": date_format(_day(work["held"]), "j F")}
                sheets = read.get(work["id"], 0)
                text = (ngettext("%(course)s %(title)s: %(n)s paper read, marks not entered", "%(course)s %(title)s: %(n)s papers read, marks not entered", sheets)
                        % {**values, "n": sheets}) if sheets else _("%(course)s %(title)s was on %(day)s, no marks yet") % values
                reminder = asked.get(work["id"])
                waits = bool(reminder and reminder.sent_by and reminder.sent_by != user)
                if waits:
                    text = _("%(name)s is waiting for the %(course)s %(title)s marks") % {**values, "name": reminder.sent_by.first_name or reminder.sent_by.username}
                tasks.append({"at": 0.1 if waits else 0.6, "do": "phone" if cover.enabled() and work["exam"] else "open", "exam": work["id"], "url": work["url"], "text": text})
    tasks.sort(key=lambda task: task["at"])
    return tasks[:7]


def _day(text):
    return timezone.datetime.fromisoformat(text).date()


def course_facts(offerings, teaches, user):
    """What Claude may know of the courses next to their days: work, class means and files. No names."""
    courses = []
    for offering in offerings:
        marks = class_marks(offering)
        seat = None if teaches else offering.enrollments.filter(student=user).values_list("pk", flat=True).first()
        work = []
        for a in offering.assessments.all():
            line = {"id": a.pk, "name": a.name}
            if a.percent is not None:
                line["share_of_course_grade_percent"] = float(Decimal(a.percent).normalize())
            if a.held_on:
                line["day"] = a.held_on.isoformat()
            values = [own[a.pk] for own in marks.values() if a.pk in own]
            if teaches:
                line["marks_entered"] = len(values)
                if values:
                    line["class_mean"] = round(sum(values) / len(values), 1)
            elif a.pk in marks.get(seat, {}):
                line["mark"] = round(marks[seat][a.pk], 1)
            work.append(line)
        found = {"course": offering.course.code, "name": offering.course.name, "work": work,
                 "files": [{"id": f.pk, "name": f.name, "kind": f.kind} for f in offering.files.defer("data", "found")
                           if teaches or f.kind != CourseFile.Kind.SOLUTION]}
        if teaches:
            found["students"] = offering.enrollments.count()
        else:
            own = marks.get(seat, {})
            found["mean_so_far"] = standing([(a.percent, own[a.pk]) for a in offering.assessments.all() if a.pk in own])
        courses.append(found)
    return courses
