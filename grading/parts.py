"""The parts of a program outcome, each with its own score (MÜDEK report template 3.2, clause 3.2.2.1).

The scores have always been kept per part (POComponent, student_component_scores); an outcome with one part is scored
as a whole. Here the head splits an outcome into MÜDEK's parts and says which part each learning outcome shows.
"""

from collections import defaultdict
from decimal import Decimal

from django.db import connection, transaction
from django.utils.translation import gettext as _
from django.utils.translation import gettext_noop

from aculator_engine import display

from .department import SEASON_ORDER
from .models import LOPOWeight, POComponent
from .services import DEPARTMENT_MIN_STUDENTS
from .signals import record_quietly
from .target import po_target

# Table 3A of MÜDEK's report template 3.2, in the order of our own outcomes. An outcome that is not here has no parts there.
PARTS = {
    "PO1": (gettext_noop("Mathematics"), gettext_noop("Natural sciences"), gettext_noop("Basic engineering"), gettext_noop("Computation"),
            gettext_noop("Topics of the discipline"), gettext_noop("Using this knowledge in complex problems")),
    "PO3": (gettext_noop("Creative solutions to complex problems"), gettext_noop("Design under realistic constraints")),
    "PO5": (gettext_noop("Literature search"), gettext_noop("Designing an experiment"), gettext_noop("Running an experiment"),
            gettext_noop("Collecting data"), gettext_noop("Analysing and interpreting results")),
    "PO6": (gettext_noop("Working alone"), gettext_noop("Teamwork within the discipline"), gettext_noop("Teamwork across disciplines")),
    "PO7": (gettext_noop("Speaking"), gettext_noop("Writing")),
    "PO9": (gettext_noop("Professional principles and responsibility"), gettext_noop("Fairness and inclusion")),
    "PO10": (gettext_noop("Project management"), gettext_noop("Economic feasibility"), gettext_noop("Entrepreneurship"), gettext_noop("Innovation")),
    "PO11": (gettext_noop("Effects on society, health, safety and environment"), gettext_noop("Legal consequences")),
}


def student_parts(students=None):
    """{student id: {component id: score}} across courses: ECTS weighted, a retaken course by its latest attempt, as in refresh_scores."""
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT student_id, component_id, sum(score * ects) / sum(ects) FROM (
                SELECT cs.student_id, cs.component_id, cs.score, o.ects::numeric AS ects,
                       dense_rank() OVER (PARTITION BY cs.student_id, o.course_id
                                          ORDER BY t.year DESC, term_season_order(t.season) DESC, o.id DESC) AS attempt
                FROM student_component_scores cs
                JOIN grading_courseoffering o ON o.id = cs.offering_id
                JOIN grading_term t ON t.id = o.term_id
                WHERE %s::bigint[] IS NULL OR cs.student_id = ANY(%s::bigint[])
            ) taken
            WHERE attempt = 1 GROUP BY 1, 2 HAVING sum(ects) > 0
            """,
            [students, students],
        )
        out = defaultdict(dict)
        for student, component, score in cursor.fetchall():
            out[student][component] = score
    return out


def components_by_po():
    """{PO id: [its components in order]}."""
    out = defaultdict(list)
    for part in POComponent.objects.select_related("program_outcome").order_by("code"):
        out[part.program_outcome_id].append(part)
    return out


def text_of(part):
    return _(part.description) if part.description else part.code


def _latest(weights):
    """The links of the latest class of every course."""
    newest = {}
    for w in weights:
        offering = w.learning_outcome.offering
        key = (offering.term.year, SEASON_ORDER[offering.term.season], offering.pk)
        newest[offering.course_id] = max(newest.get(offering.course_id, key), key)
    return [w for w in weights if newest[w.learning_outcome.offering.course_id][2] == w.learning_outcome.offering_id]


def outcomes(rows):
    """Every outcome that has parts at MÜDEK or here: its parts with mean and courses, and the learning outcomes that show them."""
    there, scores = components_by_po(), defaultdict(list)
    for person in student_parts().values():
        for part, score in person.items():
            scores[part].append(score)
    links = defaultdict(list)
    for w in LOPOWeight.objects.select_related("component", "learning_outcome__offering__course", "learning_outcome__offering__term"):
        links[w.component.program_outcome_id].append(w)
    out, target = [], Decimal(po_target())
    for row in rows:
        po, have = row["po"], there.get(row["po"].pk, [])
        split = len(have) > 1
        if not split and po.code not in PARTS:
            continue
        names = [(p.code, text_of(p)) for p in have] if split else [("abcdefgh"[i], _(text)) for i, text in enumerate(PARTS[po.code])]
        los, courses = {}, defaultdict(set)
        for w in _latest(links[po.pk]):
            lo = w.learning_outcome
            los.setdefault(lo, set()).add(w.component.code)
            courses[w.component.code].add(lo.offering.course.code)
        pieces = []
        for part in have if split else ():
            values = scores[part.pk]
            mean = display(sum(values) / len(values)) if len(values) >= DEPARTMENT_MIN_STUDENTS else None
            pieces.append({"code": part.code, "text": text_of(part), "mean": mean, "low": mean is not None and mean < target, "courses": sorted(courses[part.code])})
        out.append({
            "po": po, "name": row.get("name", ""), "split": split, "names": names, "parts": pieces, "missing": [p for p in pieces if p["mean"] is None],
            "los": [{"id": lo.pk, "course": lo.offering.course.code, "code": lo.code, "text": lo.description,
                     "marks": [(code, text, not split or code in chosen) for code, text in names]}
                    for lo, chosen in sorted(los.items(), key=lambda x: (x[0].offering.course.code, x[0].code))],
        })
    return out


@transaction.atomic
def save(po, chosen):
    """Score `po` by its parts. chosen: {learning outcome id: part codes}; one with no part, or not named, counts for every part.

    What is said about the latest class holds for the earlier classes of the course with the same learning outcome.
    """
    have = list(POComponent.objects.select_for_update().filter(program_outcome=po).order_by("code"))
    if len(have) < 2:
        if po.code not in PARTS:
            return
        first = {p.code: p for p in have}
        for code, text in zip("abcdefgh", PARTS[po.code], strict=False):
            if code in first:
                POComponent.objects.filter(pk=first[code].pk).update(description=text)
        POComponent.objects.bulk_create(POComponent(program_outcome=po, code=code, description=text)
                                        for code, text in zip("abcdefgh", PARTS[po.code], strict=False) if code not in first)
        have = list(POComponent.objects.filter(program_outcome=po).order_by("code"))
    levels, links = defaultdict(list), list(LOPOWeight.objects.filter(component__program_outcome=po).select_related("component", "learning_outcome__offering"))
    was = defaultdict(set)
    for w in links:
        levels[w.learning_outcome].append(w.weight)
        was[w.learning_outcome].add(w.component_id)
    codes = {p.code for p in have}
    said = {lo: set(chosen[lo.pk]) & codes for lo in levels if lo.pk in chosen}
    same = {(lo.offering.course_id, lo.description): part for lo, part in said.items() if lo.description}
    split_now = len({p.pk for p in have} - {c for ids in was.values() for c in ids})
    for lo, weights in levels.items():
        wanted = said.get(lo, same.get((lo.offering.course_id, lo.description)))
        if wanted is None and not split_now:
            continue  # nothing was said about it: it stays as it is
        parts = {p.pk for p in have if not wanted or p.code in wanted}
        if parts != was[lo]:
            _link(lo, po, parts, round(sum(weights) / len(weights)))


def _link(lo, po, parts, level):
    LOPOWeight.objects.filter(learning_outcome=lo, component__program_outcome=po)._raw_delete("default")
    LOPOWeight.objects.bulk_create(LOPOWeight(learning_outcome=lo, component_id=part, weight=level) for part in sorted(parts))
    record_quietly(lo)


@transaction.atomic
def join(po):
    """Score `po` as a whole again; the levels stay."""
    have = list(POComponent.objects.select_for_update().filter(program_outcome=po).order_by("code"))
    if len(have) < 2:
        return
    levels = defaultdict(list)
    for w in LOPOWeight.objects.filter(component__program_outcome=po).select_related("learning_outcome"):
        levels[w.learning_outcome].append(w.weight)
    for lo, weights in levels.items():
        _link(lo, po, {have[0].pk}, round(sum(weights) / len(weights)))
    POComponent.objects.filter(pk=have[0].pk).update(description=po.description)
    POComponent.objects.filter(pk__in=[p.pk for p in have[1:]]).delete()
