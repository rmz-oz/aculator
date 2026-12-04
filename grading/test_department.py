"""The head's PO overview on the start page and the planned action per weak PO."""

from decimal import Decimal

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import TestCase
from django.urls import reverse

from .access import HEAD, INSTRUCTOR, STUDENT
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
    POAction,
    POComponent,
    ProgramOutcome,
    Term,
)


class DepartmentOverviewTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        users = get_user_model().objects
        groups = {name: Group.objects.get_or_create(name=name)[0] for name in (STUDENT, INSTRUCTOR, HEAD)}
        cls.head = users.create_user("head")
        cls.head.groups.add(groups[HEAD])
        cls.teacher = users.create_user("teacher")
        cls.teacher.groups.add(groups[INSTRUCTOR])
        term = Term.objects.create(year=2026, season=Term.Season.FALL)
        cls.weak = ProgramOutcome.objects.create(code="PO1", description="Solve problems")
        strong = ProgramOutcome.objects.create(code="PO2", description="Communicate")
        components = [POComponent.objects.create(program_outcome=po, code="a") for po in (cls.weak, strong)]
        # Two courses, six students each: PO1 lands below 70 in WEAK, PO2 above it.
        for code, score in (("WEAK", 50), ("OKAY", 90)):
            course = Course.objects.create(code=code, name=code, ects=5)
            offering = CourseOffering.objects.create(course=course, term=term)
            offering.instructors.add(cls.teacher)
            component = components[0] if code == "WEAK" else components[1]
            lo = LearningOutcome.objects.create(offering=offering, code="LO1")
            LOPOWeight.objects.create(learning_outcome=lo, component=component, weight=1)
            final = Assessment.objects.create(offering=offering, name="Final", max_score=Decimal(100))
            AssessmentLOWeight.objects.create(assessment=final, learning_outcome=lo, weight=Decimal(1))
            for i in range(6):
                student = users.create_user(f"{code.lower()}{i}")
                student.groups.add(groups[STUDENT])
                enrollment = Enrollment.objects.create(offering=offering, student=student)
                Grade.objects.create(enrollment=enrollment, assessment=final, score=Decimal(score + i))
        cls.weak_offering = CourseOffering.objects.get(course__code="WEAK")
        refresh_materialized_views()

    def test_head_sees_weak_po_and_its_course(self):
        self.client.force_login(self.head)
        response = self.client.get(reverse("home"))
        self.assertContains(response, "1 PO below 70")
        self.assertContains(response, 'id="action-PO1"')
        self.assertNotContains(response, 'id="action-PO2"')
        self.assertContains(response, reverse("course_report", args=[self.weak_offering.pk]))
        self.assertContains(response, "52.5")

    def test_instructor_gets_no_overview(self):
        self.client.force_login(self.teacher)
        response = self.client.get(reverse("home"))
        self.assertNotContains(response, "po-overview-title")

    def test_head_writes_and_clears_an_action(self):
        self.client.force_login(self.head)
        response = self.client.post(reverse("po_action"), {"program_outcome": self.weak.pk, "text": "Extra lab"})
        self.assertRedirects(response, f"{reverse('home')}?saved=PO1#action-PO1")
        action = POAction.objects.get(program_outcome=self.weak)
        self.assertEqual((action.text, action.updated_by, action.score_then), ("Extra lab", self.head, Decimal("52.5")))
        page = self.client.get(response["Location"])
        self.assertContains(page, "Extra lab")
        self.assertContains(page, "action planned")
        self.client.post(reverse("po_action"), {"program_outcome": self.weak.pk, "text": "  "})
        self.assertFalse(POAction.objects.exists())

    def test_only_the_head_writes_actions(self):
        self.client.force_login(self.teacher)
        response = self.client.post(reverse("po_action"), {"program_outcome": self.weak.pk, "text": "Mine"})
        self.assertEqual(response.status_code, 404)
        self.assertFalse(POAction.objects.exists())
        self.client.logout()
        self.assertEqual(self.client.post(reverse("po_action")).status_code, 302)
        self.assertEqual(self.client.get(reverse("po_action")).status_code, 302)
