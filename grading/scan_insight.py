"""What a pile of read cover sheets says, before anything is saved (decision 0015).

questions() looks at the exam: which question was hard, and which one did not
tell strong students from weak ones. forecast() looks at the program: the class
means of the learning and program outcomes as they would be with these sums.
"""

from decimal import Decimal
from statistics import StatisticsError, correlation

from aculator_engine import display

from .models import LearningOutcome, ProgramOutcome
from .services import MIN_ASSESSMENTS_FOR_SCORE, scores_with_evidence_by_enrollment
from .target import po_target

# Under this many sheets one student moves the correlation too much to show it.
MIN_SHEETS = 20
HARD = 40  # percent of the points, class mean
SEPARATES = 0.2  # item-rest correlation below this: the question does not tell students apart


def sheet_sum(sheet):
    return sum(s or 0 for s in sheet.scores)


def questions(session, sheets):
    """Per question, over the marks that can be right: the mean, the range, how many got it all or under half,
    the outcomes it measures, and how it goes with the rest of the exam.

    `separates` is the correlation between a question and the sum of the other
    questions (item-rest correlation). Near zero, students who did well on the
    rest did no better here: often an unclear question or a wrong answer key.
    """
    out = []
    asked = session.assessment.questions
    same = [q["max"] for q in asked] == session.question_max
    for i, maximum in enumerate(session.question_max):
        points = [s.scores[i] or 0 for s in sheets]
        fair = [s.scores[i] for s in sheets if s.scores[i] is not None and s.scores[i] <= maximum]  # an empty box or 74 of 9 is a reading to check
        row = {"number": i + 1, "max": maximum, "mean": None, "separates": None, "note": "", "points": None, "least": None, "most": None,
               "read": len(fair), "full": sum(p == maximum for p in fair), "low": sum(p < maximum / 2 for p in fair),
               "topic": asked[i]["topic"] if same else "", "los": sorted(asked[i]["los"]) if same else []}
        if fair:
            row["points"], row["least"], row["most"] = round(sum(fair) / len(fair), 1), min(fair), max(fair)
            row["mean"] = round(100 * sum(fair) / len(fair) / maximum)
        if len(sheets) >= MIN_SHEETS and len(session.question_max) > 1:
            rest = [sheet_sum(s) - p for s, p in zip(sheets, points)]
            try:
                row["separates"] = round(correlation(points, rest), 2)
            except StatisticsError:  # everyone got the same points
                row["separates"] = None
            if row["separates"] is not None and row["separates"] < SEPARATES:
                row["note"] = "separates"
            elif row["mean"] is not None and row["mean"] < HARD:
                row["note"] = "hard"
        out.append(row)
    return out


def _class_means(results, index):
    """{key: mean} of the students with enough evidence, as on the class report."""
    values = {}
    for result in results.values():
        scores, counts = result[index], result[index + 2]
        for key, score in scores.items():
            if counts.get(key, 0) >= MIN_ASSESSMENTS_FOR_SCORE:
                values.setdefault(key, []).append(score)
    return {key: (sum(v) / len(v), len(v)) for key, v in values.items()}


def forecast(session, sheets):
    """The outcomes this assessment feeds: class means now and with these sums.

    Both means are over the students whose sheets are read, so the difference
    is the exam's and not a change of who is counted. A sum over the
    assessment's maximum is left out, as the import would refuse it.
    """
    assessment = session.assessment
    sums = {s.student_number: sheet_sum(s) for s in sheets}
    enrollments = [
        e for e in assessment.offering.enrollments.select_related("student")
        if sums.get(e.student.username, assessment.max_score + 1) <= assessment.max_score
    ]
    unsaved = {
        (e.pk, assessment.pk): (Decimal(sums[e.student.username]), assessment.max_score) for e in enrollments
    }
    now = scores_with_evidence_by_enrollment(enrollments)
    then = scores_with_evidence_by_enrollment(enrollments, unsaved)

    los = LearningOutcome.objects.filter(
        assessment_weights__assessment=assessment, assessment_weights__weight__gt=0,
    ).distinct()
    pos = ProgramOutcome.objects.filter(components__lo_weights__learning_outcome__in=los).distinct()
    target = Decimal(po_target())

    def rows(outcomes, index, key):
        before, after = _class_means(now, index), _class_means(then, index)
        for outcome in outcomes:
            was, mean = before.get(key(outcome)), after.get(key(outcome))
            yield {
                "code": outcome.code, "description": outcome.description,
                "before": float(display(was[0])) if was else None,
                "after": float(display(mean[0])) if mean else None,
                "students": mean[1] if mean else 0,
                "met": bool(mean and mean[0] >= target),
            }

    def number(row):
        return int("".join(c for c in row["code"] if c.isdigit()) or 0)

    return {
        "target": float(target),
        "los": sorted(rows(los, 0, lambda lo: lo.pk), key=number),
        "pos": sorted(rows(pos, 1, lambda po: po.code), key=number),
    }
