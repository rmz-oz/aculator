from decimal import Decimal

from django.core import mail
from django.db import transaction
from django.test import TestCase, override_settings

from .models import Course, CourseOffering, Grade, Term
from .score_changes import _queued, _send_queued
from .test_department import DepartmentOverviewTests
from .weak_po import crossings, message, recipients


class WeakPOTests(TestCase):
    setUpTestData = classmethod(DepartmentOverviewTests.setUpTestData.__func__)

    def test_crossings(self):
        self.assertEqual(crossings({"A": 70, "B": 60, "C": 80},
                                   {"A": 69, "B": 50, "C": 70, "D": 40}, 70), {"A": (70, 69)})

    @override_settings(WEAK_PO_EMAIL=True)
    def test_grade_change_notifies_staff_once(self):
        for user in (self.head, self.teacher):
            user.email = f"{user.username}@example.com"
            user.save()
        from django.db import connection

        connection.run_on_commit.clear()
        grades = Grade.objects.filter(enrollment__offering__course__code="OKAY")
        for score in (60, 50):
            with self.captureOnCommitCallbacks(execute=True), transaction.atomic():
                for grade in grades:
                    grade.score = Decimal(score)
                    grade.save()
        self.assertEqual(sorted(m.to[0] for m in mail.outbox), ["head@example.com", "teacher@example.com"])
        self.assertTrue(all("PO2" in m.subject for m in mail.outbox))

    def staff_emails(self):
        for user in (self.head, self.teacher):
            user.email = f"{user.username}@example.com"
            user.save()

    def lower_okay(self):
        from django.db import connection

        connection.run_on_commit.clear()
        grades = Grade.objects.filter(enrollment__offering__course__code="OKAY")
        for score in (60, 50):
            with self.captureOnCommitCallbacks(execute=True), transaction.atomic():
                for grade in grades:
                    grade.score = Decimal(score)
                    grade.save()

    @override_settings(SITE_URL="https://example.com/")
    def test_message_in_both_languages_with_link(self):
        subject, body = message("PO2", Decimal("70.2"), Decimal("69.4"))
        self.assertIn("PO2 is below target", subject)
        self.assertIn("PO2 hedefin altında", subject)
        self.assertIn("from 70.2 to 69.4", body)
        self.assertIn("70,2 puandan 69,4 puana", body)
        self.assertTrue(body.endswith("https://example.com/?view=skills"))

    def test_instructor_of_an_earlier_term_is_left_out(self):
        self.staff_emails()
        self.assertIn("teacher@example.com", recipients("PO2"))
        later = Term.objects.create(year=2027, season=Term.Season.SPRING)
        CourseOffering.objects.create(course=Course.objects.create(code="NEW", name="NEW", ects=5), term=later)
        self.assertEqual(recipients("PO2"), ["head@example.com"])

    @override_settings(WEAK_PO_EMAIL=True)
    def test_inside_a_request_sent_after_the_response(self):
        self.staff_emails()
        token = _queued.set([])
        try:
            self.lower_okay()
            self.assertEqual(mail.outbox, [])
        finally:
            _send_queued()
            _queued.reset(token)
        self.assertEqual(len(mail.outbox), 2)
