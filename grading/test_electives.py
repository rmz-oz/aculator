from django.contrib.auth import get_user_model
from django.test import TestCase

from .electives import elective_suggestions
from .models import Course, CourseOffering, Enrollment, LearningOutcome, LOPOWeight, POComponent, ProgramOutcome, Term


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
        self.assertEqual(elective_suggestions(self.student, self.rows)[0]['courses'], [])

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
