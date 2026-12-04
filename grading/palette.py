"""What the command palette (#53) finds for a query, limited to what the user may open.

Staff find courses (their class reports) and students (their profiles); a
student finds their own POs (how each score was computed). Each result is
the same link the pages themselves use, so the palette opens nothing the
user could not reach by clicking.
"""

from django.contrib.auth import get_user_model
from django.db import connection
from django.db.models import Q
from django.urls import reverse
from django.utils.translation import gettext as _

from .access import HEAD, INSTRUCTOR, STUDENT, report_offerings, role_of
from .models import ProgramOutcome
from .services import SEASON_ORDER

LIMIT = 8


def _courses(user, query):
    offerings = (
        report_offerings(user)
        .filter(Q(course__code__icontains=query) | Q(course__name__icontains=query))
        .select_related("course", "term")
    )
    # Newest term first, as on the start page.
    offerings = sorted(
        offerings, key=lambda o: (-o.term.year, -SEASON_ORDER.get(o.term.season, 0), o.course.code),
    )[:LIMIT]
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
    words = query.split()
    for word in words:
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
    # The Turkish pages call a PO "PÇ" (#49).
    query = query.replace("PÇ", "PO").replace("pç", "po").replace("Pç", "PO")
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
        return (courses[:take] + students)[:LIMIT]
    if role == STUDENT:
        return _own_outcomes(user, query)
    return []
