
import os
import sys
from collections import defaultdict

import django

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
django.setup()

from django.core.management import execute_from_command_line

from grading import services, views
from grading.models import Enrollment


def department_scores_on_demand(
    min_students=services.DEPARTMENT_MIN_STUDENTS,
):
    enrollments = list(
        Enrollment.objects.select_related(
            "offering__course",
            "offering__term",
        )
    )

    results = services._component_results(enrollments)

    counting = services.counting_enrollments(
        enrollments,
        lambda e: bool(results[e.pk][1]),
    )

    components = defaultdict(list)

    for enrollment in enrollments:
        if enrollment.pk not in counting:
            continue

        for key, score in results[enrollment.pk][1].items():
            components[(enrollment.student_id, key)].append(
                (score, services.Decimal(enrollment.offering.ects))
            )

    student_components = defaultdict(dict)

    for (student_id, key), pairs in components.items():
        score = services.weighted_mean(pairs)

        if score is not None:
            student_components[student_id][key] = score

    department = defaultdict(list)

    for scores in student_components.values():
        for code, score in services._po_display_scores(scores).items():
            department[code].append((score, services.ONE))

    return {
        code: services.weighted_mean(pairs)
        for code, pairs in department.items()
        if len(pairs) >= min_students
    }


if __name__ == "__main__":
    if os.environ.get("BENCHMARK_ON_DEMAND") == "1":
        views.report_scores_from_views = (
            services.scores_with_evidence_by_enrollment
        )
        views.department_po_scores = department_scores_on_demand

        print("Benchmark mode: ON-DEMAND")
    else:
        print("Benchmark mode: PRECOMPUTED")

    execute_from_command_line(sys.argv)
