"""Command palette (#53): what each role finds."""

import io

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from .access import HEAD, INSTRUCTOR, STUDENT
from .materialized_views import refresh_materialized_views
from .models import Course, CourseOffering, Enrollment, Term


class PaletteTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("fake_data", students=12, years=1, stdout=io.StringIO())
        refresh_materialized_views()
        users = get_user_model().objects
        cls.head = users.create_user(username="head")
        cls.head.groups.add(Group.objects.get(name=HEAD))
        cls.teacher = users.create_user(username="teacher")
        cls.teacher.groups.add(Group.objects.get(name=INSTRUCTOR))
        cls.taught = CourseOffering.objects.filter(enrollments__isnull=False).order_by("pk").first()
        cls.taught.instructors.add(cls.teacher)
        cls.other = CourseOffering.objects.exclude(course=cls.taught.course).order_by("pk").first()
        cls.student = Enrollment.objects.filter(offering=cls.taught).order_by("pk").first().student
        cls.student.groups.add(Group.objects.get(name=STUDENT))
        cls.stranger = Enrollment.objects.exclude(offering__course=cls.taught.course).exclude(
            student__enrollments__offering=cls.taught
        ).first().student

    def find(self, user, query):
        self.client.force_login(user)
        response = self.client.get(reverse("search"), {"q": query})
        self.assertEqual(response.status_code, 200)
        return response.json()["results"]

    def urls(self, user, query):
        return [r["url"] for r in self.find(user, query)]

    def test_instructor_finds_only_their_courses_and_students(self):
        self.assertIn(reverse("course_report", args=[self.taught.pk]), self.urls(self.teacher, self.taught.course.code))
        self.assertNotIn(reverse("course_report", args=[self.other.pk]), self.urls(self.teacher, self.other.course.code))
        self.assertIn(reverse("student_profile", args=[self.student.pk]), self.urls(self.teacher, self.student.username))
        self.assertEqual(self.urls(self.teacher, self.stranger.username), [])

    def test_head_finds_every_course_and_student(self):
        self.assertIn(reverse("course_report", args=[self.other.pk]), self.urls(self.head, self.other.course.code))
        self.assertIn(reverse("student_profile", args=[self.stranger.pk]), self.urls(self.head, self.stranger.username))

    def test_student_finds_only_their_own_scored_pos(self):
        results = self.find(self.student, "PO")
        self.assertTrue(results)
        for result in results:
            self.assertTrue(result["url"].startswith(f"/students/{self.student.pk}/outcomes/"), result)
            self.assertEqual(self.client.get(result["url"]).status_code, 200)
        self.assertEqual(self.find(self.student, self.taught.course.code), [])
        self.assertEqual(self.find(self.student, "PÇ1"), self.find(self.student, "PO1"))

    def test_every_link_opens(self):
        for user, query in ((self.teacher, self.taught.course.code), (self.head, "fake")):
            for url in self.urls(user, query):
                self.client.force_login(user)
                self.assertEqual(self.client.get(url).status_code, 200, url)

    def test_empty_query_and_signed_out(self):
        self.assertEqual(self.find(self.head, "  "), [])
        self.client.logout()
        self.assertEqual(self.client.get(reverse("search"), {"q": "a"}).status_code, 302)

    def test_at_most_eight_and_both_kinds(self):
        results = self.find(self.head, "f")
        self.assertLessEqual(len(results), 8)
        urls = [r["url"] for r in results]
        self.assertTrue(any("/report/" in u for u in urls), urls)
        self.assertTrue(any("/profile/" in u for u in urls), urls)

    def test_a_nul_byte_is_ignored(self):
        self.client.force_login(self.head)
        self.assertEqual(self.client.get(reverse("search"), {"q": "f\x00"}).status_code, 200)

    def test_turkish_po_in_any_case(self):
        for query in ("pç1", "Pç1", "pÇ1", "PÇ1"):
            self.assertEqual(self.find(self.student, query), self.find(self.student, "PO1"), query)

    def test_newest_term_first(self):
        # Three terms of one year and one of the year before: year, then season.
        course = Course.objects.create(code="ORD101", name="Ordering", ects=5)
        for year, season in ((2030, "spring"), (2030, "fall"), (2029, "fall"), (2030, "summer")):
            term, _ = Term.objects.get_or_create(year=year, season=season)
            CourseOffering.objects.create(course=course, term=term, ects=5)
        found = [r["detail"] for r in self.find(self.head, "ORD101")]
        self.assertEqual(found, [
            f"class report, {Term.objects.get(year=y, season=s)}"
            for y, s in ((2030, "fall"), (2030, "summer"), (2030, "spring"), (2029, "fall"))
        ])

    def test_staff_who_are_students_find_their_own_pos(self):
        self.student.groups.add(Group.objects.get(name=INSTRUCTOR))
        urls = self.urls(self.student, "PO1")
        self.assertIn(reverse("po_detail", args=[self.student.pk, "PO1"]), urls)

    def test_every_page_has_the_palette(self):
        self.client.force_login(self.teacher)
        response = self.client.get(reverse("home"))
        self.assertContains(response, 'class="palette"')
        self.assertContains(response, "palette.js")
