from decimal import Decimal
from typing import TypedDict

from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from .grade_import import grades_fingerprint, validate_score
from .models import Grade


class ALMSGrade(TypedDict):
    student_number: str
    score: str | None


class ALMSItem(TypedDict):
    id: str
    name: str
    max_score: str
    grades: list[ALMSGrade]


def assessment_snapshot(assessment):
    return {
        "max_score": str(assessment.max_score),
        "grades": grades_fingerprint(assessment),
    }


STATES = {
    "new": gettext_lazy("New"),
    "changed": gettext_lazy("Changed"),
    "unchanged": gettext_lazy("Unchanged"),
    "skipped": gettext_lazy("Skipped"),
    "unmatched": gettext_lazy("Unmatched"),
    "invalid": gettext_lazy("Invalid"),
}


def _state(row, code, reason=None):
    row["code"] = code
    row["state"] = STATES[code]
    if reason:
        row["reason"] = reason


def build_preview(items, mappings, assessments, enrollments):
    """Build display rows and pending writes from a normalized gradebook.

    Returns (rows, errors, batches, unmatched_items). An item the instructor
    leaves unmatched is listed once by name, not once per student.
    """
    rows = []
    errors = []
    batches = []
    unmatched_items = []
    used_assessments = set()

    for item in items:
        assessment_id = mappings.get(item["id"], "")
        if not assessment_id:
            unmatched_items.append(item["name"])
            continue

        assessment = assessments.get(assessment_id)
        if assessment is None:
            errors.append(_("Select an assessment in this course."))
            continue
        if assessment.pk in used_assessments:
            errors.append(_("Each assessment can be matched to only one ALMS item."))
            continue
        used_assessments.add(assessment.pk)

        if Decimal(item["max_score"]) != assessment.max_score:
            errors.append(
                _("%(item)s and %(assessment)s have different maximum scores.")
                % {"item": item["name"], "assessment": assessment.name}
            )
            continue

        existing = {grade.enrollment_id: grade for grade in assessment.term_grades()}
        seen = set()
        scores = []

        for grade in item["grades"]:
            number = grade["student_number"]
            raw_score = grade["score"]
            row = {
                "item": item["name"],
                "assessment": assessment.name,
                "student_number": number,
                "score": raw_score,
            }
            enrollment = enrollments.get(number)

            if enrollment is None:
                _state(row, "unmatched", _("Student is not enrolled in this course."))
            elif raw_score is None:
                _state(row, "skipped", _("No grade in ALMS."))
            elif enrollment.pk in seen:
                _state(row, "invalid", _("Student appears more than once."))
                errors.append(_("%(item)s, %(student)s: Student appears more than once.") % {
                    "item": item["name"], "student": number,
                })
            else:
                seen.add(enrollment.pk)
                score, error = validate_score(raw_score, assessment.max_score)
                old = existing.get(enrollment.pk)

                if error:
                    _state(row, "invalid", error)
                    errors.append(f"{item['name']}, {number}: {error}")
                elif old is None:
                    _state(row, "new")
                    scores.append([enrollment.pk, str(score)])
                elif (old.status, old.score) != (Grade.Status.GRADED, score):
                    _state(row, "changed")
                    row["old_score"] = _("Absent") if old.status == Grade.Status.ABSENT else old.score
                    scores.append([enrollment.pk, str(score)])
                else:
                    _state(row, "unchanged")
                    row["old_score"] = old.score

            rows.append(row)

        if scores:
            batches.append({
                "assessment_id": assessment.pk,
                "snapshot": assessment_snapshot(assessment),
                "scores": scores,
            })

    return rows, errors, batches, unmatched_items
