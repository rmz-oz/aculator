"""What a course card shows (_course.html): the class's outcomes as a small ring, and which marks are in."""

from decimal import Decimal

from django.contrib.auth.decorators import login_required
from django.db import connection
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.views.decorators.http import require_GET

from .access import report_offerings
from .ring import class_slices, outcome_names, outcome_texts
from .services import MIN_ASSESSMENTS_FOR_SCORE, display
from .target import po_target


def _outcomes(offerings):
    """{offering: {code: (class mean, thin)}}. As on the class report, one graded assessment is too thin for a number."""
    pks = [o.pk for o in offerings]
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT offering_id, code, max(n) FROM (
                SELECT e.offering_id, p.code, count(DISTINCT coalesce(a.replaces_id, a.id)) AS n
                FROM grading_grade g
                JOIN grading_enrollment e ON e.id = g.enrollment_id
                JOIN grading_assessment a ON a.id = g.assessment_id
                JOIN grading_assessmentloweight w ON w.assessment_id = coalesce(a.replaces_id, a.id)
                JOIN grading_lopoweight l ON l.learning_outcome_id = w.learning_outcome_id
                JOIN grading_pocomponent c ON c.id = l.component_id
                JOIN grading_programoutcome p ON p.id = c.program_outcome_id
                WHERE e.offering_id = ANY(%s)
                GROUP BY e.offering_id, e.id, p.code
            ) graded GROUP BY 1, 2
            """,
            [pks],
        )
        graded = {(offering, code): n for offering, code, n in cursor.fetchall()}
        cursor.execute(
            """
            SELECT s.offering_id, p.code, avg(s.score)
            FROM course_po_scores s JOIN grading_programoutcome p ON p.id = s.program_outcome_id
            WHERE s.offering_id = ANY(%s) GROUP BY 1, 2
            """,
            [pks],
        )
        found = {}
        for offering, code, mean in cursor.fetchall():
            found.setdefault(offering, {})[code] = (display(mean), graded.get((offering, code), 0) < MIN_ASSESSMENTS_FOR_SCORE)
    return found


def add_cards(terms):
    """Fill every course of the start page's terms with its ring and its marks."""
    items = [item for group in terms for item in group["courses"]]
    if not items:
        return
    found, names, target, today = _outcomes([i["offering"] for i in items]), outcome_names(), Decimal(po_target()), timezone.localdate()
    for item in items:
        offering, outcomes = item["offering"], found.get(item["offering"].pk, {})
        scores = {code: mean for code, (mean, thin) in outcomes.items() if not thin}
        thin = outcomes.keys() - scores.keys()
        # In the order of the days; work without a day stands last.
        works = sorted(offering.assessments.all(), key=lambda a: (a.held_on is None, a.held_on or today, a.name))
        for work in works:
            work.late = not work.graded and work.held_on is not None and work.held_on < today
        lowest = min(scores, key=scores.get, default=None)
        item.update(
            works=works, late=sum(w.late for w in works), marked=sum(bool(w.graded) for w in works), measured=len(scores), thin=len(thin),
            slices=[{"turn": -10 * i, "code": code, "name": name, "score": scores.get(code), "thin": code in thin, "below": code in scores and scores[code] < target}
                    for i, (code, name) in enumerate(names.items())],
            lowest={"name": names.get(lowest) or lowest, "score": scores[lowest], "below": scores[lowest] < target} if lowest else None,
        )


@login_required
@require_GET
def class_outcomes(request, offering_id):
    """What stands behind every slice of a course's small ring: the class, and the exams the score comes from."""
    offering = get_object_or_404(report_offerings(request.user).select_related("course", "term"), pk=offering_id)
    texts, code = dict(outcome_texts()), offering.course.code
    return JsonResponse({
        s["code"]: {
            "thin": s["thin"], "text": texts.get(s["code"], "").removeprefix(f"{s['name']}. "), "students": s["students"], "reached": s["students"] - s["below"],
            "parts": [{"name": p["name"].removeprefix(f"{code} "), "score": p["score"], "share": round(p["share"] * 100)}
                      for p in sorted(s["parts"], key=lambda p: -p["share"])],
        }
        for s in class_slices([offering]) if s["score"] is not None or s["thin"]
    })
