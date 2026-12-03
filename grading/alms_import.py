from decimal import Decimal
from typing import TypedDict

from django.utils.translation import gettext as _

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


def build_preview(items, mappings, assessments, enrollments):
    """Build display rows and pending writes from a normalized gradebook."""
    rows = []
    errors = []
    batches = []
    used_assessments = set()

    for item in items:
        assessment_id = mappings.get(item["id"], "")
        if not assessment_id:
            for grade in item["grades"]:
                rows.append({
                    **grade,
                    "item": item["name"],
                    "state": _("Unmatched"),
                    "reason": _("No assessment selected."),
                })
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
                row.update(state=_("Unmatched"), reason=_("Student is not enrolled in this course."))
            elif raw_score is None:
                row.update(state=_("Skipped"), reason=_("No grade in ALMS."))
            elif enrollment.pk in seen:
                row.update(state=_("Invalid"), reason=_("Student appears more than once."))
                errors.append(_("%(item)s, %(student)s: Student appears more than once.") % {
                    "item": item["name"], "student": number,
                })
            else:
                seen.add(enrollment.pk)
                score, error = validate_score(raw_score, assessment.max_score)
                old = existing.get(enrollment.pk)

                if error:
                    row.update(state=_("Invalid"), reason=error)
                    errors.append(f"{item['name']}, {number}: {error}")
                elif old is None:
                    row["state"] = _("New")
                    scores.append([enrollment.pk, str(score)])
                elif (old.status, old.score) != (Grade.Status.GRADED, score):
                    row["state"] = _("Changed")
                    row["old_score"] = _("Absent") if old.status == Grade.Status.ABSENT else old.score
                    scores.append([enrollment.pk, str(score)])
                else:
                    row["state"] = _("Unchanged")
                    row["old_score"] = old.score

            rows.append(row)

        if scores:
            batches.append({
                "assessment_id": assessment.pk,
                "snapshot": assessment_snapshot(assessment),
                "scores": scores,
            })

    return rows, errors, batches