"""The load test's on-demand mode (#50) computes what the precomputed one reads.

benchmark_server.py swaps two reads for versions that recompute every grade on
each request: the department PO means (profile) and the class report scores.
If either drifts from the app, the benchmark measures something the app does
not do, so both are compared here, on fake data with a retake, a makeup and
an absence added, the rules fake_data alone does not produce (#104, #105, #72).
"""

import io
from decimal import Decimal

from django.core.management import call_command
from django.db import connection
from django.test import TestCase

from benchmark_server import department_scores_on_demand

from .materialized_views import refresh_materialized_views
from .models import Assessment, AssessmentLOWeight, CourseOffering, Enrollment, Grade
from .services import (
    department_po_scores,
    report_scores_from_views,
    scores_with_evidence_by_enrollment,
)

TOL = Decimal("1e-6")


class OnDemandTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("fake_data", students=12, years=2, stdout=io.StringIO())
        first = Enrollment.objects.select_related("offering__term").order_by("pk").first()
        offering = first.offering

        # Absent from one assessment of several.
        absent = Grade.objects.filter(enrollment=first).order_by("pk").first()
        Grade.objects.filter(pk=absent.pk).update(status=Grade.Status.ABSENT, score=0)

        # A makeup replacing the offering's last assessment, taken by one student.
        final = offering.assessments.order_by("-pk").first()
        makeup = Assessment.objects.create(
            offering=offering, name="Makeup", max_score=final.max_score, replaces=final,
        )
        for weight in final.lo_weights.all():
            AssessmentLOWeight.objects.create(
                assessment=makeup, learning_outcome=weight.learning_outcome, weight=weight.weight,
            )
        Grade.objects.create(
            enrollment=first, assessment=makeup, score=final.max_score, term=offering.term,
        )

        # A retake: the same student in a later offering of the same course.
        later = CourseOffering.objects.filter(course=offering.course).exclude(
            enrollments__student=first.student,
        ).order_by("-term__year").first()
        retake = Enrollment.objects.create(offering=later, student=first.student)
        for assessment in later.assessments.all():
            Grade.objects.create(
                enrollment=retake, assessment=assessment, score=assessment.max_score / 2, term=later.term,
            )
        connection.run_on_commit.clear()

    def setUp(self):
        refresh_materialized_views()

    def test_same_department_means_as_the_view(self):
        for min_students in (1, 5):
            precomputed = department_po_scores(min_students=min_students)
            on_demand = department_scores_on_demand(min_students=min_students)
            self.assertTrue(precomputed)
            self.assertEqual(set(precomputed), set(on_demand))
            for code, score in precomputed.items():
                self.assertAlmostEqual(Decimal(score), Decimal(on_demand[code]), delta=TOL, msg=code)

    def test_same_class_report_as_the_views(self):
        enrollments = list(Enrollment.objects.select_related("offering"))
        precomputed = report_scores_from_views(enrollments)
        on_demand = scores_with_evidence_by_enrollment(enrollments)
        self.assertEqual(set(precomputed), set(on_demand))
        for pk, (los, pos, lo_counts, po_counts) in precomputed.items():
            other = on_demand[pk]
            self.assertEqual((lo_counts, po_counts), (other[2], other[3]), pk)
            for mine, theirs in ((los, other[0]), (pos, other[1])):
                self.assertEqual(set(mine), set(theirs), pk)
                for key, score in mine.items():
                    self.assertAlmostEqual(Decimal(score), Decimal(theirs[key]), delta=TOL, msg=(pk, key))
