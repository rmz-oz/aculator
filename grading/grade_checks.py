"""Plausible but wrong: what the import preview points at before saving (decision 0015).

Every value here passed validation: it is a number between 0 and the maximum.
These checks compare the list with the assessment's maximum, with the class's
other assessments and with each student's other work, and say what looks wrong.
They never stop the import; the instructor decides.
"""

from dataclasses import dataclass, field
from itertools import pairwise
from statistics import median

from django.utils.formats import number_format
from django.utils.translation import gettext as _

from .models import Grade

MIN_STUDENTS = 10        # fewer than this says little about a class
USUAL_MAXIMA = (5, 10, 20, 25, 50)
LOW_SCALE = 0.55         # the best score of the list, as a share of the maximum
SAME_SHARE = 0.9         # this many equal scores: the same list twice
FAR = 30                 # points out of 100 away from what the student's other work suggests
SPREADS = 3.5            # and this many usual spreads of the class
MAX_STUDENTS_NAMED = 8


@dataclass
class Warning:
    kind: str
    text: str
    students: list = field(default_factory=list)


def _exceptions(scores):
    """Rows that may not fit the pattern: one, or one in twenty of a large class."""
    return max(1, len(scores) // 20)


def _percent(score, maximum):
    return float(score) * 100 / float(maximum)


def _scale(assessment, scores):
    """A list graded out of 20 typed into an assessment out of 100."""
    ranked, maximum = sorted(scores.values()), float(assessment.max_score)
    best = ranked[-1 - _exceptions(ranked)]
    if float(best) > LOW_SCALE * maximum:
        return None
    usual = next((m for m in USUAL_MAXIMA if float(best) <= m < maximum), None)
    if usual is None or float(best) <= usual / 2:
        return None
    under = sum(s <= usual for s in ranked)
    return Warning("scale", _(
        "%(under)s of %(n)s scores are %(usual)s or less, and this assessment is out of %(max)s. "
        "Were these graded out of %(usual)s?"
    ) % {"under": under, "n": len(ranked), "max": number_format(assessment.max_score.normalize()), "usual": usual})


def _same_list(assessment, scores, others):
    """The Midterm list imported as the Final."""
    for other, theirs in others.items():
        shared = scores.keys() & theirs.keys()
        if len(shared) < MIN_STUDENTS:
            continue
        same = sum(scores[e] == theirs[e] for e in shared)
        if same >= SAME_SHARE * len(shared):
            return Warning("same", _(
                "%(same)s of %(n)s scores are the same as in %(other)s. Is this the %(other)s list?"
            ) % {"same": same, "n": len(shared), "other": other.name})
    return None


def _sorted_column(rows):
    """The score column sorted on its own in Excel: scores climb in student number order."""
    numbers, scores = [e.student.username for e, _s in rows], [s for _e, s in rows]
    if numbers != sorted(numbers) or len(set(scores)) < MIN_STUDENTS:
        return None
    # A row corrected later breaks the order without explaining it.
    falls = sum(a > b for a, b in pairwise(scores))
    climbs = sum(a < b for a, b in pairwise(scores))
    if min(falls, climbs) <= _exceptions(scores):
        return Warning("sorted", _(
            "The scores run in order from the first student to the last. "
            "Was the score column sorted without the student numbers?"
        ))
    return None


def _typing_mistake(score, maximum, expected):
    """A slipped digit that would put the score near what is expected, or None."""
    text = format(score.normalize(), "f")
    candidates = []
    whole, _dot, rest = text.partition(".")
    if len(whole) == 2 and whole[0] != whole[1]:
        candidates.append(whole[::-1].lstrip("0") + (f".{rest}" if rest else ""))
    candidates.append(format((score * 10).normalize(), "f"))
    for candidate in candidates:
        if candidate and float(candidate) <= float(maximum) and abs(_percent(candidate, maximum) - expected) <= 12:
            return number_format(type(score)(candidate))
    return None


def _far_from_other_work(assessment, rows, others):
    """Scores far from what the student's other grades in this course suggest.

    Expected: the class median here plus how far the student usually is from
    the class median. A student is named only when the gap is large in points
    and large next to how much this class varies anyway.
    """
    percents = {e.pk: _percent(s, assessment.max_score) for e, s in rows}
    distance = {}
    for other, theirs in others.items():
        if len(theirs) < MIN_STUDENTS:
            continue
        values = {e: _percent(s, other.max_score) for e, s in theirs.items()}
        middle = median(values.values())
        for enrollment, value in values.items():
            distance.setdefault(enrollment, []).append(value - middle)
    here = median(percents.values())
    expected = {e: max(0, min(100, here + median(d))) for e, d in distance.items() if e in percents}
    if len(expected) < MIN_STUDENTS:
        return None
    gaps = {e: percents[e] - expected[e] for e in expected}
    spread = 1.4826 * median(abs(g) for g in gaps.values())
    far = sorted(
        ((e, s) for e, s in rows if abs(gaps.get(e.pk, 0)) >= max(FAR, SPREADS * spread)),
        key=lambda row: -abs(gaps[row[0].pk]),
    )
    if not far:
        return None
    lines = []
    for enrollment, score in far[:MAX_STUDENTS_NAMED]:
        # On the scale of this assessment: what the student's other work points to.
        about = round(expected[enrollment.pk] * float(assessment.max_score) / 100)
        guess = _typing_mistake(score, assessment.max_score, expected[enrollment.pk])
        values = {"student": enrollment.student.username, "score": number_format(score.normalize()), "about": about, "guess": guess}
        if score == 0:
            text = _("%(student)s: 0, other work suggests about %(about)s. Was the student absent?")
        elif guess:
            text = _("%(student)s: %(score)s, other work suggests about %(about)s. Is it %(guess)s?")
        else:
            text = _("%(student)s: %(score)s, other work suggests about %(about)s.")
        lines.append(text % values)
    more = len(far) - len(lines)
    if more:
        lines.append(_("and %(n)s more") % {"n": more})
    return Warning("far", _("Far from the student's other work in this course"), lines)


def check_scores(assessment, rows):
    """Warnings for a parsed list of (enrollment, score), the most telling first."""
    if len(rows) < MIN_STUDENTS:
        return []
    scores = {e.pk: s for e, s in rows}
    others = {}
    grades = Grade.objects.filter(
        term_id=assessment.offering.term_id, assessment__offering_id=assessment.offering_id,
        status=Grade.Status.GRADED,
    ).exclude(assessment=assessment).select_related("assessment")
    for grade in grades:
        others.setdefault(grade.assessment, {})[grade.enrollment_id] = grade.score
    whole_list = [w for w in (
        _scale(assessment, scores), _same_list(assessment, scores, others), _sorted_column(rows),
    ) if w]
    # When the whole list is wrong, naming students one by one only hides it.
    if whole_list:
        return whole_list
    far = _far_from_other_work(assessment, rows, others)
    return [far] if far else []
