"""The head of department's overview: every PO across terms, and what feeds the weak ones.

All numbers come from the score tables (course_po_scores, department_po_means),
so the page costs a few grouped queries however many grades there are.
"""

from decimal import Decimal

from django.db import connection

from aculator_engine import display

from .models import CourseOffering, POAction, ProgramOutcome, Term
from .services import DEPARTMENT_MIN_STUDENTS, department_po_scores
from .target import po_target

TERMS_SHOWN = 4
WEAKEST_COURSES = 3
SEASON_ORDER = {Term.Season.SPRING: 1, Term.Season.SUMMER: 2, Term.Season.FALL: 3}


def _po_order(code):
    digits = "".join(ch for ch in code if ch.isdigit())
    return int(digits) if digits else 0


def overview():
    """Rows for every PO, the terms shown, and the POs below target with their weakest courses."""
    target = Decimal(po_target())
    with connection.cursor() as cursor:
        # Each class report's PO mean, then those means averaged per term: every
        # course counts once, however many students it has. A repeated course
        # counts in the term it was taken, as its class report shows it.
        cursor.execute(
            """
            SELECT program_outcome_id, term_id, avg(mean), sum(students)
            FROM (
                SELECT c.program_outcome_id, o.term_id, avg(c.score) AS mean, count(*) AS students
                FROM course_po_scores c JOIN grading_courseoffering o ON o.id = c.offering_id
                GROUP BY 1, 2, c.offering_id
            ) per_class
            GROUP BY 1, 2
            """
        )
        per_term = {(po, term): (mean, students) for po, term, mean, students in cursor.fetchall()}
    terms = sorted(
        Term.objects.filter(pk__in={term for _po, term in per_term}),
        key=lambda t: (t.year, SEASON_ORDER.get(t.season, 0)),
    )[-TERMS_SHOWN:]
    department = department_po_scores()
    actions = {a.program_outcome_id: a for a in POAction.objects.select_related("updated_by")}

    rows = []
    for po in sorted(ProgramOutcome.objects.all(), key=lambda p: _po_order(p.code)):
        mean = display(department.get(po.code))
        cells = []
        for term in terms:
            value, students = per_term.get((po.pk, term.pk), (None, 0))
            shown = display(value) if students >= DEPARTMENT_MIN_STUDENTS else None
            cells.append({"value": shown, "below": shown is not None and shown < target})
        rows.append({
            "trend": _trend(terms, cells, target),
            "po": po,
            "mean": mean,
            "below": mean is not None and mean < target,
            "measured": mean is not None,
            "cells": cells,
            "action": actions.get(po.pk),
        })

    # Below target, or with an action already written: a PO that recovered
    # keeps its note, so the head sees whether the action helped.
    below = [row for row in rows if row["below"] or row["action"]]
    if below and terms:
        _weakest_courses(below, terms[-1])
    return {
        "rows": rows, "terms": terms, "below": below, "target": po_target(),
        "below_count": sum(row["below"] for row in rows),
    }


TREND_WIDTH, TREND_HEIGHT, TREND_PAD = 120, 32, 6


def _trend(terms, cells, target):
    """An inline line chart of one PO across the shown terms, or None under two points.

    The y range always holds the target, so the dashed target line is in view
    and a dip below it reads as one.
    """
    points = [(i, term, cell["value"]) for i, (term, cell) in enumerate(zip(terms, cells)) if cell["value"] is not None]
    if len(points) < 2:
        return None
    values = [value for _i, _term, value in points] + [target]
    low, high = float(min(values)) - 2, float(max(values)) + 2
    step = (TREND_WIDTH - 2 * TREND_PAD) / max(len(terms) - 1, 1)

    def y(value):
        return round(TREND_HEIGHT - TREND_PAD - (float(value) - low) / (high - low) * (TREND_HEIGHT - 2 * TREND_PAD), 1)

    marks = [
        {"x": round(TREND_PAD + i * step, 1), "y": y(value), "below": value < target, "term": term, "value": value}
        for i, term, value in points
    ]
    return {
        "width": TREND_WIDTH, "height": TREND_HEIGHT,
        "line": " ".join(f"{m['x']},{m['y']}" for m in marks),
        "marks": marks,
        "target_y": y(target),
        "first": marks[0], "last": marks[-1],
    }


def write_action(user, po, text):
    """Keep what the head plans for an outcome, with the score of the day; an empty text takes it away."""
    if not text:
        POAction.objects.filter(program_outcome=po).delete()
        return
    POAction.objects.update_or_create(program_outcome=po, defaults={"text": text, "updated_by": user, "score_then": display(department_po_scores().get(po.code))})


def term_matrix(term):
    """Every PO by every course of `term`, for the department export (#36).

    The numbers match the overview: a course cell needs DEPARTMENT_MIN_STUDENTS
    scored students, and the bottom row averages the class means, every course
    counting once.
    """
    pos = sorted(ProgramOutcome.objects.all(), key=lambda p: _po_order(p.code))
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT c.offering_id, c.program_outcome_id, avg(c.score), count(*)
            FROM course_po_scores c JOIN grading_courseoffering o ON o.id = c.offering_id
            WHERE o.term_id = %s
            GROUP BY 1, 2
            """,
            [term.pk],
        )
        cells = {(offering, po): (mean, students) for offering, po, mean, students in cursor.fetchall()}
    offerings = CourseOffering.objects.filter(term=term, pk__in={o for o, _po in cells})
    courses = []
    for offering in offerings.select_related("course").order_by("course__code"):
        found = [cells.get((offering.pk, po.pk), (None, 0)) for po in pos]
        courses.append({
            "offering": offering,
            "scores": [display(mean) if students >= DEPARTMENT_MIN_STUDENTS else None for mean, students in found],
        })
    means = []
    for po in pos:
        found = [value for (_offering, po_id), value in cells.items() if po_id == po.pk]
        enough = sum(students for _mean, students in found) >= DEPARTMENT_MIN_STUDENTS
        means.append(display(sum(mean for mean, _students in found) / len(found)) if enough else None)
    return {
        "term": term, "target": Decimal(po_target()), "pos": pos, "courses": courses, "department_means": means,
        "actions": dict(POAction.objects.values_list("program_outcome_id", "text")),
    }


def _weakest_courses(rows, term):
    """For each PO below target, the courses of `term` with the lowest mean on it."""
    by_po = {row["po"].pk: row for row in rows}
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT c.program_outcome_id, c.offering_id, avg(c.score), count(*)
            FROM course_po_scores c JOIN grading_courseoffering o ON o.id = c.offering_id
            WHERE o.term_id = %s AND c.program_outcome_id = ANY(%s)
            GROUP BY 1, 2
            HAVING count(*) >= %s
            ORDER BY 3
            """,
            [term.pk, list(by_po), DEPARTMENT_MIN_STUDENTS],
        )
        found = cursor.fetchall()
    offerings = CourseOffering.objects.select_related("course", "term").in_bulk({o for _p, o, _m, _n in found})
    for row in rows:
        row["term"] = term
        row["courses"] = [
            {"offering": offerings[offering], "mean": display(mean), "students": students}
            for po, offering, mean, students in found if po == row["po"].pk
        ][:WEAKEST_COURSES]
