from decimal import Decimal

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import TestCase
from django.urls import reverse

from .access import INSTRUCTOR, STUDENT
from .electives import elective_suggestions
from .materialized_views import refresh_materialized_views
from .models import (
    Assessment,
    AssessmentLOWeight,
    Course,
    CourseOffering,
    Enrollment,
    Grade,
    LearningOutcome,
    LOPOWeight,
    POComponent,
    ProgramOutcome,
    Term,
)


class ElectiveSuggestionsTests(TestCase):
    def setUp(self):
        self.student = get_user_model().objects.create_user(username='student')
        po = ProgramOutcome.objects.create(code='PO1')
        self.component = POComponent.objects.create(program_outcome=po, code='a')
        self.term = Term.objects.create(year=2026, season='fall')
        self.rows = [{'code': 'PO1', 'below_target': True, 'components_below': ['PO1.a']}]

    def offering(self, code, weight, elective=True, term=None):
        course, _ = Course.objects.get_or_create(code=code, defaults={
            'name': code, 'ects': 5, 'is_elective': elective,
        })
        offering = CourseOffering.objects.create(course=course, term=term or self.term)
        lo = LearningOutcome.objects.create(offering=offering, code='LO1')
        LOPOWeight.objects.create(learning_outcome=lo, component=self.component, weight=weight)
        return offering

    def test_ranking_and_explanation(self):
        self.offering('E1', 2)
        self.offering('E2', 5)
        self.offering('R1', 5, elective=False)
        courses = elective_suggestions(self.student, self.rows)[0]['courses']
        self.assertEqual([item['course'].code for item in courses], ['E2', 'E1'])
        self.assertEqual(courses[0]['reasons'][0]['component'], 'PO1.a')
        self.assertEqual(courses[0]['strength'], 5)

    def test_taken_course_excluded(self):
        offering = self.offering('E1', 5)
        Enrollment.objects.create(student=self.student, offering=offering)
        self.assertEqual(elective_suggestions(self.student, self.rows), [])

    def test_no_weak_outcome(self):
        self.assertEqual(elective_suggestions(self.student, []), [])

    def test_latest_offering_only(self):
        old = Term.objects.create(year=2025, season='fall')
        self.offering('E1', 5, term=old)
        self.offering('E1', 2)
        self.assertEqual(elective_suggestions(self.student, self.rows)[0]['courses'][0]['strength'], 2)

    def test_single_component_display_name(self):
        self.offering("E1", 5)
        self.rows[0]["components_below"] = ["PO1"]
        self.assertEqual(elective_suggestions(self.student, self.rows)[0]["courses"][0]["strength"], 5)


class ElectiveSuggestionsPageTests(TestCase):
    """The profile shows the suggestions to the student, and not to an instructor."""

    @classmethod
    def setUpTestData(cls):
        users = get_user_model().objects
        cls.student = users.create_user("student")
        cls.student.groups.add(Group.objects.get_or_create(name=STUDENT)[0])
        cls.teacher = users.create_user("teacher")
        cls.teacher.groups.add(Group.objects.get_or_create(name=INSTRUCTOR)[0])
        term = Term.objects.create(year=2026, season="fall")
        component = POComponent.objects.create(program_outcome=ProgramOutcome.objects.create(code="PO1"), code="a")
        for code, elective in (("CORE", False), ("ELEC", True)):
            course = Course.objects.create(code=code, name=f"{code} course", ects=5, is_elective=elective)
            offering = CourseOffering.objects.create(course=course, term=term)
            lo = LearningOutcome.objects.create(offering=offering, code="LO1", description="Model a system")
            LOPOWeight.objects.create(learning_outcome=lo, component=component, weight=4)
            if elective:
                continue
            offering.instructors.add(cls.teacher)
            enrollment = Enrollment.objects.create(offering=offering, student=cls.student)
            for name in ("Midterm", "Final"):
                exam = Assessment.objects.create(offering=offering, name=name, max_score=Decimal(100))
                AssessmentLOWeight.objects.create(assessment=exam, learning_outcome=lo, weight=Decimal("0.5"))
                Grade.objects.create(enrollment=enrollment, assessment=exam, score=Decimal(40))
        refresh_materialized_views()

    def test_student_sees_suggestion(self):
        self.client.force_login(self.student)
        response = self.client.get(reverse("student_profile", args=[self.student.pk]))
        self.assertContains(response, "Elective course suggestions")
        self.assertContains(response, "ELEC")
        self.assertContains(response, "Model a system")

    def test_instructor_does_not(self):
        self.client.force_login(self.teacher)
        response = self.client.get(reverse("student_profile", args=[self.student.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "Elective course suggestions")


class DemoElectiveTests(TestCase):
    def test_existing_demo_database_gets_its_elective(self):
        from .demo_scenarios import ELECTIVE, mark_elective

        Course.objects.create(code=ELECTIVE[0], name=ELECTIVE[1], ects=ELECTIVE[2])
        self.assertEqual(mark_elective(), 1)
        self.assertTrue(Course.objects.get(code=ELECTIVE[0]).is_elective)
        self.assertEqual(mark_elective(), 0)
