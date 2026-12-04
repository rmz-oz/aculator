"""Grades of a term that has ended are not changed by accident (audit, December 4)."""

import json
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TransactionTestCase
from django.urls import reverse

from .access import INSTRUCTOR, STUDENT
from .models import Assessment, Course, CourseOffering, Enrollment, Grade, Term


class ClosedTermTests(TransactionTestCase):
    def setUp(self):
        users = get_user_model().objects
        teacher_group, _ = Group.objects.get_or_create(name=INSTRUCTOR)
        student_group, _ = Group.objects.get_or_create(name=STUDENT)
        self.teacher = users.create_user("teacher")
        self.teacher.groups.add(teacher_group)
        course = Course.objects.create(code="CSE101", name="Programming", ects=5)
        old = Term.objects.create(year=2025, season=Term.Season.FALL)
        new = Term.objects.create(year=2026, season=Term.Season.SPRING)
        self.assessments = {}
        for term in (old, new):
            offering = CourseOffering.objects.create(course=course, term=term)
            offering.instructors.add(self.teacher)
            student = users.create_user(f"s{term.year}")
            student.groups.add(student_group)
            Enrollment.objects.create(offering=offering, student=student)
            self.assessments[term.year] = Assessment.objects.create(
                offering=offering, name="Final", max_score=Decimal(100),
            )
        self.client.force_login(self.teacher)

    def upload(self, year):
        url = reverse("grade_import", args=[self.assessments[year].pk])
        data = SimpleUploadedFile("final.csv", f"student_number,score\ns{year},75\n".encode())
        return self.client.post(url, {"csv_file": data, "action": "import"})

    def test_current_term_saves_as_before(self):
        self.assertEqual(self.upload(2026).status_code, 200)
        self.assertTrue(Grade.objects.filter(assessment=self.assessments[2026]).exists())

    def test_closed_term_says_so_and_saves_nothing(self):
        page = self.client.get(reverse("grade_import", args=[self.assessments[2025].pk]))
        self.assertContains(page, "2025 Fall is closed")
        self.assertNotContains(page, 'id="upload"')
        response = self.upload(2025)
        self.assertEqual(response.status_code, 409)
        self.assertContains(response, "This term is closed", status_code=409)
        grid = self.client.post(
            reverse("grade_import", args=[self.assessments[2025].pk]),
            json.dumps({"rows": [{"student_number": "s2025", "score": "75"}]}),
            content_type="application/json",
        )
        self.assertEqual(grid.status_code, 409)
        confirm = self.client.post(
            reverse("grade_import", args=[self.assessments[2025].pk]), {"action": "confirm", "preview_token": "x"},
        )
        self.assertEqual(confirm.status_code, 409)
        self.assertFalse(Grade.objects.filter(assessment=self.assessments[2025]).exists())

    def test_opened_closed_term_saves(self):
        url = reverse("grade_import", args=[self.assessments[2025].pk])
        self.assertRedirects(self.client.post(url, {"action": "open_closed_term"}), url)
        page = self.client.get(url)
        self.assertNotContains(page, "is closed")
        self.assertContains(page, 'id="upload"')
        self.assertEqual(self.upload(2025).status_code, 200)
        self.assertTrue(Grade.objects.filter(assessment=self.assessments[2025]).exists())

    def test_opening_needs_the_course(self):
        other = get_user_model().objects.create_user("other")
        other.groups.add(Group.objects.get(name=INSTRUCTOR))
        self.client.force_login(other)
        url = reverse("grade_import", args=[self.assessments[2025].pk])
        self.assertEqual(self.client.post(url, {"action": "open_closed_term"}).status_code, 404)

    def test_every_other_write_asks_too(self):
        old = self.assessments[2025]
        offering = old.offering
        writes = [
            (reverse("assessment_weights", args=[offering.pk]), {}),
            (reverse("syllabus_import", args=[offering.pk]), {"action": "save"}),
            (reverse("add_makeup", args=[old.pk]), {}),
            (reverse("alms_grade_import", args=[offering.pk]), {"action": "confirm"}),
        ]
        for url, data in writes:
            with self.subTest(url=url):
                response = self.client.post(url, data)
                self.assertEqual(response.status_code, 409)
                self.assertContains(response, "Edit 2025 Fall anyway", status_code=409)
        self.assertFalse(Assessment.objects.filter(replaces=old).exists())
        open_url = reverse("open_closed_term", args=[offering.pk])
        back = reverse("add_makeup", args=[old.pk])
        self.assertRedirects(self.client.post(open_url, {"next": back}), back, fetch_redirect_response=False)
        self.assertEqual(self.client.post(back).status_code, 302)
        self.assertTrue(Assessment.objects.filter(replaces=old).exists())

    def test_open_goes_back_only_to_this_site(self):
        url = reverse("open_closed_term", args=[self.assessments[2025].offering.pk])
        self.assertRedirects(
            self.client.post(url, {"next": "https://evil.example/"}), reverse("home"), fetch_redirect_response=False,
        )
