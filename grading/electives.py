"""Rank catalog electives using the latest offering's LO-to-component links."""
from collections import defaultdict

from .models import CourseOffering, Enrollment, LOPOWeight
from .services import attempt_order


def elective_suggestions(student, rows, limit=3):
    """Return suggestions for evidenced, below-target components only.

    A PO with no mapped elective is left out: there is nothing to suggest.

    Rank by total mapped contribution levels, not predicted grades. Each
    course uses one offering, and already enrolled courses are excluded.
    """
    weak = {row['code']: set(row['components_below']) for row in rows if row['below_target']}
    if not weak:
        return []
    taken = Enrollment.objects.filter(student=student).values_list('offering__course_id', flat=True)
    offerings = CourseOffering.objects.filter(course__is_elective=True).exclude(
        course_id__in=taken
    ).select_related('course', 'term')
    latest = {}
    for offering in sorted(offerings, key=attempt_order):
        latest[offering.course_id] = offering
    by_id = {offering.pk: offering for offering in latest.values()}
    links = LOPOWeight.objects.filter(
        learning_outcome__offering_id__in=by_id,
        component__program_outcome__code__in=weak,
    ).select_related('learning_outcome', 'component__program_outcome')
    matches = defaultdict(lambda: defaultdict(list))
    for link in links:
        po = link.component.program_outcome.code
        component = f'{po}.{link.component.code}'
        if component in weak[po] or po in weak[po]:
            matches[po][link.learning_outcome.offering_id].append({
                'lo': link.learning_outcome.code, 'description': link.learning_outcome.description,
                'component': component, 'weight': link.weight,
            })
    result = []
    for po in weak:
        courses = []
        for offering_id, reasons in matches[po].items():
            courses.append({
                'course': by_id[offering_id].course,
                'term': by_id[offering_id].term,
                'strength': sum(reason['weight'] for reason in reasons),
                'reasons': sorted(reasons, key=lambda r: (r['component'], r['lo'])),
            })
        courses.sort(key=lambda item: (-item['strength'], item['course'].code))
        if courses:
            result.append({'code': po, 'courses': courses[:limit]})
    return result
