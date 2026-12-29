"""The weekly plan of the courses: which week it is, what is taught and what is due.

The plans of the demo come from the courses' own Fall 2026 syllabuses
(plans_2026_fall.json). A day changed by an announcement carries the new day.
"""

import json
from datetime import timedelta
from pathlib import Path

from django.db.models import Max, Min
from django.utils import timezone

from .access import visible_offerings
from .models import Course, CourseOffering, Enrollment, PlanItem, Term

PLANS = Path(__file__).with_name("plans_2026_fall.json")


def current_offerings(user, today=None):
    """The user's offerings of the term whose plan is running, else of none."""
    today = today or timezone.localdate()
    running = PlanItem.objects.filter(date__gte=today - timedelta(days=21), date__lte=today + timedelta(days=120))
    term = running.order_by("date").values_list("offering__term", flat=True).first()
    if term is None:
        return CourseOffering.objects.none()
    return visible_offerings(user).filter(term=term).select_related("course", "term")


def week_of(term, day):
    """The week of the term, counted from the Monday of its first lecture."""
    first = PlanItem.objects.filter(offering__term=term).aggregate(Min("date"))["date__min"]
    if first is None:
        return None
    return (day - (first - timedelta(days=first.weekday()))).days // 7 + 1


def period(term, today):
    """("study", first day) in the week before the finals begin, ("finals", last day) until they end, else None.

    Read from the finals on the calendars of the term, so it holds for everybody, also with no final of their own.
    """
    days = PlanItem.objects.filter(offering__term=term, kind=PlanItem.Kind.EXAM, title__istartswith="final").aggregate(a=Min("date"), b=Max("date"))
    if days["a"] is None:
        return None
    monday = days["a"] - timedelta(days=days["a"].weekday())
    if monday - timedelta(days=7) <= today < monday:
        return "study", days["a"]
    return ("finals", days["b"]) if monday <= today <= days["b"] else None


def facts(user, today=None, ids=False):
    """The user's calendar as Claude sees it, or None without a running plan. Courses and dates only.

    ids: with the number of every line, so that Claude can say which one to move.
    """
    today = today or timezone.localdate()
    offerings = list(current_offerings(user, today).prefetch_related("plan"))
    courses, missing = [], []
    for offering in offerings:
        items = list(offering.plan.all())
        if not items:
            missing.append(f"{offering.course.code} {offering.course.name}")
            continue
        courses.append({
            "course": f"{offering.course.code} {offering.course.name}",
            "plan": [(f"[{item.pk}] " if ids else "") + _line(item, today) for item in items],
        })
    if not courses:
        return None
    now = period(offerings[0].term, today)
    where = {} if now is None else {"period": {
        "study": f"This is study week: the week to revise before the finals. The first final of the term is on {now[1]:%A} {now[1].day} {now[1]:%B}.",
        "finals": f"The finals are on. The last known one is on {now[1]:%A} {now[1].day} {now[1]:%B}.",
    }[now[0]]}
    return {
        "today": f"{today:%A} {today.day} {today:%B %Y}",
        "week_of_term": week_of(offerings[0].term, today),
        **where,
        "courses": courses,
        "courses_without_a_plan": missing,
    }


def _line(item, today):
    days = (item.date - today).days
    when = {0: "today", 1: "tomorrow", -1: "yesterday"}.get(days, f"in {days} days" if days > 0 else f"{-days} days ago")
    if days and (item.date - timedelta(days=item.date.weekday())) == (today - timedelta(days=today.weekday())):
        when += ", this week"
    week = f"week {item.week} of the course, " if item.week else ""
    given = f", handed out {item.given_on:%d %B}" if item.given_on else ""
    title = f"{item.title} / {item.title_tr}" if item.title_tr else item.title
    return f"{item.date:%A} {item.date.day} {item.date:%B} ({when}): {week}{item.kind}: {title}{given}"


def load_plans(teachers, students, wait_for_upload=()):
    """Put the plans of the four courses in the 2026 Fall term. Safe to run again: a plan already there stays as it is.

    teachers: {course code: [user]}. A course in wait_for_upload gets its people but no plan: its
    instructor uploads the syllabus. Returns the course codes that got their plan now.
    """
    term, _created = Term.objects.get_or_create(year=2026, season=Term.Season.FALL)
    added = []
    for code, plan in json.loads(PLANS.read_text(encoding="utf-8")).items():
        course, _created = Course.objects.get_or_create(code=code, defaults={"name": plan["name"], "ects": 6})
        offering, _created = CourseOffering.objects.get_or_create(course=course, term=term)
        offering.instructors.add(*teachers.get(code, ()))
        for student in students:
            Enrollment.objects.get_or_create(offering=offering, student=student)
        if code in wait_for_upload or offering.plan.exists():
            continue
        PlanItem.objects.bulk_create(
            PlanItem(offering=offering, kind=kind, week=week, date=date, title=title, title_tr=title_tr)
            for kind, week, date, title, title_tr in plan["items"]
        )
        added.append(code)
    return added
