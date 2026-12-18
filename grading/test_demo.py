from io import StringIO

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from . import access
from .demo import DEMO_HEAD, DEMO_INSTRUCTOR, DEMO_STUDENT, ensure_demo_accounts
from .models import CourseOffering, Enrollment, Grade


def quiet(*args, **kwargs):
    call_command(*args, stdout=StringIO(), **kwargs)


class DemoAccountsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        quiet("demo_data", "--clean", students=5)

    def test_one_account_per_role(self):
        User = get_user_model()
        self.assertEqual(access.role_of(User.objects.get(username=DEMO_STUDENT)), access.STUDENT)
        self.assertEqual(access.role_of(User.objects.get(username=DEMO_INSTRUCTOR)), access.INSTRUCTOR)
        self.assertEqual(access.role_of(User.objects.get(username=DEMO_HEAD)), access.HEAD)

    def test_demo_accounts_have_no_password(self):
        for username in (DEMO_STUDENT, DEMO_INSTRUCTOR, DEMO_HEAD):
            self.assertFalse(get_user_model().objects.get(username=username).has_usable_password())

    def test_every_fake_student_is_a_student(self):
        students = get_user_model().objects.filter(username__startswith="fake_student_")
        self.assertEqual(students.count(), 5)
        self.assertTrue(all(access.role_of(s) == access.STUDENT for s in students))

    def test_instructor_teaches_offerings_with_students(self):
        instructor = get_user_model().objects.get(username=DEMO_INSTRUCTOR)
        offerings = CourseOffering.objects.filter(instructors=instructor)
        self.assertEqual(set(offerings.values_list("course__code", flat=True)), {"CSE203", "CSE301"})
        self.assertTrue(access.visible_enrollments(instructor).exists())

    def test_running_again_adds_nothing(self):
        grades = Grade.objects.count()
        users = get_user_model().objects.count()
        quiet("demo_data", "--if-empty")
        ensure_demo_accounts()
        self.assertEqual(Grade.objects.count(), grades)
        self.assertEqual(get_user_model().objects.count(), users)


class DemoSwitchTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        quiet("demo_data", "--clean", students=5)

    def switch(self, role):
        return self.client.post(reverse("demo_switch", args=[role]))

    def test_off_by_default(self):
        self.assertEqual(self.switch("head").status_code, 404)
        self.assertNotContains(self.client.get(reverse("login")), "Demo, sign in as")

    @override_settings(DEMO=True)
    def test_login_page_offers_the_three_roles(self):
        page = self.client.get(reverse("login"))
        self.assertContains(page, "Demo, sign in as")
        for role in ("student", "instructor", "head"):
            self.assertContains(page, reverse("demo_switch", args=[role]))

    @override_settings(DEMO=True)
    def test_student_lands_on_their_profile(self):
        student = get_user_model().objects.get(username=DEMO_STUDENT)
        response = self.switch("student")
        self.assertRedirects(response, reverse("home"), fetch_redirect_response=False)
        self.assertRedirects(
            self.client.get(reverse("home")), reverse("student_profile", args=[student.pk])
        )

    @override_settings(DEMO=True)
    def test_switching_changes_the_role(self):
        self.switch("instructor")
        page = self.client.get(reverse("home"))
        self.assertContains(page, "Deniz Demo, instructor")
        self.assertContains(page, "CSE301")
        self.assertNotContains(page, "CSE101")

        self.switch("head")
        page = self.client.get(reverse("home"))
        self.assertContains(page, "Selin Demo, head of department")
        self.assertContains(page, "CSE101")

    @override_settings(DEMO=True)
    def test_get_and_unknown_roles_do_nothing(self):
        self.assertEqual(self.client.get(reverse("demo_switch", args=["head"])).status_code, 405)
        self.assertEqual(self.switch("admin").status_code, 404)
        self.assertNotIn("_auth_user_id", self.client.session)

    @override_settings(DEMO=True)
    def test_needs_csrf(self):
        client = self.client_class(enforce_csrf_checks=True)
        self.assertEqual(client.post(reverse("demo_switch", args=["head"])).status_code, 403)

    @override_settings(DEMO=True)
    def test_stale_page_offers_a_fresh_button(self):
        """A tab opened before a sign in elsewhere: the old token fails, the page explains and one click works."""
        client = self.client_class(enforce_csrf_checks=True)
        client.get(reverse("login"))
        stale = client.cookies["csrftoken"].value
        client.cookies["csrftoken"] = "x" * 32
        page = client.post(reverse("demo_switch", args=["instructor"]), {"csrfmiddlewaretoken": stale})
        self.assertEqual(page.status_code, 403)
        self.assertContains(page, "This page was out of date", status_code=403)
        self.assertNotIn("_auth_user_id", client.session)
        token = page.context["csrf_token"]
        client.post(reverse("demo_switch", args=["instructor"]), {"csrfmiddlewaretoken": str(token)})
        self.assertIn("_auth_user_id", client.session)

    def test_stale_form_elsewhere_links_back(self):
        client = self.client_class(enforce_csrf_checks=True)
        page = client.post(reverse("logout"), HTTP_REFERER="http://testserver/how/")
        self.assertContains(page, 'href="http://testserver/how/"', status_code=403)
        page = client.post(reverse("logout"), HTTP_REFERER="https://evil.example/")
        self.assertNotContains(page, "evil.example", status_code=403)


    @override_settings(DEMO=True)
    def test_shut_on_a_database_with_real_students(self):
        """DEMO=1 left on after real data arrives: nobody becomes head of department in one click."""
        real = get_user_model().objects.create_user("2021123456", password="x")
        real.groups.add(Group.objects.get(name=access.STUDENT))
        Enrollment.objects.create(offering=CourseOffering.objects.first(), student=real)
        for role in ("student", "instructor", "head"):
            with self.subTest(role):
                self.assertEqual(self.switch(role).status_code, 404)
                self.assertNotIn("_auth_user_id", self.client.session)
        get_user_model().objects.filter(username=DEMO_HEAD).delete()
        self.assertEqual(ensure_demo_accounts(), [])
        self.assertFalse(get_user_model().objects.filter(username=DEMO_HEAD).exists())


class DemoScenarioTests(TestCase):
    """The realistic mistakes (#100) on a small department; positions come from the seed."""

    @classmethod
    def setUpTestData(cls):
        quiet("demo_data", students=60)

    def test_scenarios_are_in(self):
        from .demo_scenarios import UNMEASURED_PO
        from .models import LearningOutcome, LOPOWeight, Term

        self.assertFalse(LOPOWeight.objects.filter(component__program_outcome__code=UNMEASURED_PO).exists())
        current = CourseOffering.objects.filter(term__year=2026, term__season="fall")
        self.assertFalse(Grade.objects.filter(assessment__offering__in=current).exclude(assessment__name="Midterm").exists())
        self.assertTrue(Grade.objects.filter(status=Grade.Status.ABSENT).exists())
        self.assertTrue(Term.objects.filter(season="summer").exists())
        self.assertEqual(CourseOffering.objects.get(course__code="CSE491").enrollments.count(), 3)
        self.assertEqual(CourseOffering.objects.get(course__code="CSE101", term__year=2025, term__season="fall")
                         .enrollments.count(), 200)
        self.assertFalse(LearningOutcome.objects.filter(
            offering__course__code="CSE303", offering__term__year=2026, offering__term__season="spring").exists())

    def test_no_grade_above_its_maximum(self):
        from django.db.models import F

        self.assertFalse(Grade.objects.filter(score__gt=F("assessment__max_score")).exists())

    def test_loading_leaves_no_grade_history(self):
        # Otherwise the history shows each scenario mistake as an edit away from the right score.
        from .models import GradeChange

        self.assertFalse(GradeChange.objects.exists())

    def test_running_again_changes_nothing(self):
        grades = sorted(Grade.objects.values_list("pk", "score", "status"))
        quiet("demo_data")
        self.assertEqual(sorted(Grade.objects.values_list("pk", "score", "status")), grades)

    def test_every_page_opens_for_the_head(self):
        self.client.force_login(get_user_model().objects.get(username=DEMO_HEAD))
        for offering in CourseOffering.objects.all():
            self.assertEqual(self.client.get(reverse("course_report", args=[offering.pk])).status_code, 200, offering)
        for student in get_user_model().objects.filter(username__startswith="fake_student_")[::7]:
            self.assertEqual(self.client.get(reverse("student_profile", args=[student.pk])).status_code, 200, student)

    def test_offering_without_learning_outcomes_says_why(self):
        self.client.force_login(get_user_model().objects.get(username=DEMO_HEAD))
        offering = CourseOffering.objects.get(course__code="CSE303", term__year=2026, term__season="spring")
        self.assertContains(self.client.get(reverse("course_report", args=[offering.pk])),
                            "No learning outcomes are defined")
