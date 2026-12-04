"""What the command palette (#53) finds for a query, limited to what the user may open.

Staff find courses (their class reports) and students (their profiles); a
student finds their own POs (how each score was computed). Each result is
the same link the pages themselves use, so the palette opens nothing the
user could not reach by clicking.
"""

import re

from django.contrib.auth import get_user_model
from django.db import connection
from django.db.models import Case, Q, Value, When
from django.urls import reverse
from django.utils.translation import gettext as _

from .access import HEAD, INSTRUCTOR, STUDENT, report_offerings, role_of
from .models import ProgramOutcome
from .services import SEASON_ORDER

LIMIT = 8


def _courses(user, query):
    # Newest term first, as on the start page; ordered and cut in the database.
    season = Case(*(When(term__season=name, then=Value(rank)) for name, rank in SEASON_ORDER.items()),
                  default=Value(0))
    offerings = (
        report_offerings(user)
        .filter(Q(course__code__icontains=query) | Q(course__name__icontains=query))
        .select_related("course", "term")
        .order_by("-term__year", season.desc(), "course__code")[:LIMIT]
    )
    return [
        {
            "label": f"{o.course.code} {o.course.name}",
            "detail": _("class report, %(term)s") % {"term": o.term},
            "url": reverse("course_report", args=[o.pk]),
        }
        for o in offerings
    ]


def _students(user, query):
    students = get_user_model().objects.filter(enrollments__isnull=False)
    if role_of(user) != HEAD:
        students = students.filter(enrollments__offering__instructors=user)
    # Three words are a full name; more only make the query longer.
    for word in query.split()[:3]:
        students = students.filter(
            Q(username__icontains=word) | Q(first_name__icontains=word) | Q(last_name__icontains=word)
        )
    students = students.distinct().order_by("last_name", "first_name", "username")[:LIMIT]
    return [
        {
            "label": s.get_full_name() or s.username,
            "detail": _("profile, %(number)s") % {"number": s.username},
            "url": reverse("student_profile", args=[s.pk]),
        }
        for s in students
    ]


def _own_outcomes(user, query):
    # A Turkish speaker may type "PÇ" (program çıktısı) for a PO; the codes stay PO1, PO2.
    query = re.sub("pç", "PO", query, flags=re.IGNORECASE)
    # Only POs with a score: po_detail has nothing to show for the others.
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT program_outcome_id FROM cross_course_po_scores WHERE student_id = %s", [user.pk],
        )
        scored = [row[0] for row in cursor.fetchall()]
    outcomes = ProgramOutcome.objects.filter(pk__in=scored).filter(
        Q(code__icontains=query) | Q(description__icontains=query)
    )
    outcomes = sorted(outcomes, key=lambda po: (int("".join(c for c in po.code if c.isdigit()) or 0), po.code))
    return [
        {
            "label": po.code,
            "detail": po.description[:90],
            "url": reverse("po_detail", args=[user.pk, po.code]),
        }
        for po in outcomes[:LIMIT]
    ]


def results(user, query):
    query = query.strip()
    if not query:
        return []
    role = role_of(user)
    if role in (INSTRUCTOR, HEAD):
        courses, students = _courses(user, query), _students(user, query)
        # Both kinds when both match: courses get what students leave, at least half.
        take = max(LIMIT - len(students), LIMIT // 2)
        found = (courses[:take] + students)[:LIMIT]
        # Staff who are also students (a teaching assistant) find their own POs too.
        if len(found) < LIMIT and user.groups.filter(name=STUDENT).exists():
            found += _own_outcomes(user, query)[:LIMIT - len(found)]
        return found
    if role == STUDENT:
        return _own_outcomes(user, query)
    return []
