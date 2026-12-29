"""What each question says about each learning outcome, for exams whose marks are known question by question.

A course mark alone gives every outcome of the exam the same score. With the paper's marks and the levels of the
questions each outcome gets its own: sum(level x mark) / sum(level x points). It counts only while it belongs to
the course mark as it stands: a mark changed elsewhere goes back to the total until the paper agrees with it.
"""

from collections import defaultdict
from decimal import Decimal

from .models import Assessment, AssessmentLOWeight, Grade, QuestionScore, ScanSheet


def sync(offerings=None):
    """Bring the table in step with the papers, the levels and the course marks. Called before every refresh."""
    exams = Assessment.objects.exclude(questions=[])
    there = QuestionScore.objects.all()
    if offerings is not None:
        exams, there = exams.filter(offering__in=offerings), there.filter(assessment__offering__in=offerings)
    exams = {exam.pk: exam for exam in exams}
    kept = {(q.enrollment_id, q.assessment_id, q.learning_outcome_id): q for q in there}
    wanted = _wanted(exams) if exams else {}
    same = {key for key, q in kept.items() if wanted.get(key) == (q.score, q.grade_score)}
    if len(same) < len(kept):
        QuestionScore.objects.filter(pk__in=[q.pk for key, q in kept.items() if key not in same]).delete()
    QuestionScore.objects.bulk_create(
        QuestionScore(enrollment_id=e, assessment_id=a, learning_outcome_id=lo, score=score, grade_score=grade)
        for (e, a, lo), (score, grade) in wanted.items() if (e, a, lo) not in same)


def _wanted(exams):
    papers = {}
    sheets = ScanSheet.objects.filter(session__assessment__in=exams, absent=False).order_by("updated_at")
    for exam, number, scores in sheets.values_list("session__assessment_id", "student_number", "scores"):
        if len(scores) == len(exams[exam].questions):
            papers[exam, number] = scores
    if not papers:
        return {}
    los = defaultdict(list)
    for exam, lo, code in AssessmentLOWeight.objects.filter(assessment__in=exams).values_list("assessment_id", "learning_outcome_id", "learning_outcome__code"):
        los[exam].append((lo, code))
    found = {}
    grades = Grade.objects.filter(assessment__in=exams, term_id__in={e.offering.term_id for e in Assessment.objects.filter(pk__in=exams).select_related("offering")}, status=Grade.Status.GRADED)
    for enrollment, exam, number, grade in grades.values_list("enrollment_id", "assessment_id", "enrollment__student__username", "score"):
        scores, questions = papers.get((exam, number)), exams[exam].questions
        if scores is None or None in scores:
            continue
        marks, points = [Decimal(str(s)) for s in scores], [Decimal(str(q["max"])) for q in questions]
        if abs(sum(marks) / sum(points) * exams[exam].max_score - grade) > Decimal("0.01"):
            continue
        for lo, code in los[exam]:
            levels = [q.get("los", {}).get(code, 0) for q in questions]
            most = sum(level * p for level, p in zip(levels, points, strict=True))
            if most:
                score = sum(level * m for level, m in zip(levels, marks, strict=True)) / most * 100
                found[enrollment, exam, lo] = (score.quantize(Decimal("1e-15")), grade)
    return found
