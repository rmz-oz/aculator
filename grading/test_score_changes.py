"""Score change notice (#52)."""

import io
from decimal import Decimal
from unittest import mock

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core import mail
from django.core.management import call_command
from django.db import connection, transaction
from django.test import TestCase, override_settings
from django.urls import reverse

from .access import INSTRUCTOR, STUDENT
from .materialized_views import refresh_materialized_views
from .models import Grade, SeenScores
from .score_changes import moved


class MovedTests(TestCase):
    def test_only_scores_that_were_there_and_changed(self):
        before = {"PO1": "70.0", "PO2": "65.5", "PO3": "80.0"}
        after = {"PO1": Decimal("72.5"), "PO2": Decimal("65.5"), "PO3": Decimal("79.0"), "PO4": Decimal("50.0")}
        self.assertEqual(
            [(c["code"], c["delta"], c["size"]) for c in moved(before, after)],
            [("PO1", Decimal("2.5"), Decimal("2.5")), ("PO3", Decimal("-1.0"), Decimal("1.0"))],
        )

    def test_po_order_is_numeric(self):
        before = {"PO10": "1.0", "PO2": "1.0"}
        after = {"PO10": Decimal("2.0"), "PO2": Decimal("2.0")}
        self.assertEqual([c["code"] for c in moved(before, after)], ["PO2", "PO10"])


class NoticeTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("fake_data", students=12, years=1, stdout=io.StringIO())
        # A grade whose change moves a PO the profile shows as a number.
        cls.grade = Grade.objects.filter(score__gt=0).order_by("pk").first()
        cls.student = cls.grade.enrollment.student
        cls.student.groups.add(Group.objects.get(name=STUDENT))
        cls.student.email = "student@example.com"
        cls.student.save()

    def setUp(self):
        connection.run_on_commit.clear()
        refresh_materialized_views()
        self.client.force_login(self.student)
        self.url = reverse("student_profile", args=[self.student.pk])

    def change_grade(self):
        with self.captureOnCommitCallbacks(execute=True), transaction.atomic():
            grade = Grade.objects.get(pk=self.grade.pk)
            grade.score = Decimal(0)
            grade.save()

    def test_first_visit_only_remembers(self):
        response = self.client.get(self.url)
        self.assertNotContains(response, "Since your last visit")
        self.assertTrue(SeenScores.objects.get(student=self.student).scores)

    def test_says_which_po_moved_once(self):
        self.client.get(self.url)
        self.change_grade()
        response = self.client.get(self.url)
        self.assertTrue(response.context["moved"])
        self.assertTrue(all(c["delta"] < 0 for c in response.context["moved"]))
        self.assertContains(response, "Since your last visit:")
        self.assertContains(response, " down ")
        self.assertNotContains(self.client.get(self.url), "Since your last visit")

    def test_someone_else_looking_does_not_count(self):
        teacher = get_user_model().objects.create_user(username="teacher")
        self.grade.enrollment.offering.instructors.add(teacher)
        teacher.groups.add(Group.objects.get(name=INSTRUCTOR))
        self.client.force_login(teacher)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["moved"], [])
        self.assertFalse(SeenScores.objects.filter(student=self.student).exists())

    def test_no_email_by_default(self):
        self.change_grade()
        self.assertEqual(mail.outbox, [])

    @override_settings(SCORE_CHANGE_EMAIL=True, SITE_URL="https://aculator.example")
    def test_email_names_the_moved_po(self):
        self.change_grade()
        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertEqual(message.to, ["student@example.com"])
        self.assertIn(" down ", message.body)
        self.assertIn(f"https://aculator.example{self.url}", message.body)

    @override_settings(SCORE_CHANGE_EMAIL=True)
    def test_no_email_when_nothing_moved(self):
        with self.captureOnCommitCallbacks(execute=True), transaction.atomic():
            Grade.objects.get(pk=self.grade.pk).save()
        self.assertEqual(mail.outbox, [])

    @override_settings(SCORE_CHANGE_EMAIL=True)
    def test_a_failed_email_still_refreshes_the_scores(self):
        self.client.get(self.url)
        failing = mock.patch("grading.score_changes.send_mass_mail", side_effect=OSError("no mail server"))
        with failing, self.assertLogs("grading.signals", level="ERROR") as logs:
            self.change_grade()
        self.assertIn("score change email failed", logs.output[0])
        self.assertTrue(self.client.get(self.url).context["moved"])
