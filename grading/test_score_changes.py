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
from .models import Enrollment, Grade, SeenScores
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
        # The student's course in the latest term: its grades always count,
        # unlike an earlier attempt a retake replaced (#104). Chosen by name,
        # not by pk: the order fake_data creates rows in is not fixed.
        cls.student = get_user_model().objects.filter(enrollments__isnull=False).order_by("username").first()
        cls.enrollment = Enrollment.objects.filter(student=cls.student).order_by(
            "-offering__term__year", "-pk",
        ).first()
        cls.grade = Grade.objects.filter(enrollment=cls.enrollment, score__gt=0).order_by("assessment__name").first()
        cls.student.groups.add(Group.objects.get(name=STUDENT))
        cls.student.email = "student@example.com"
        cls.student.save()

    def setUp(self):
        connection.run_on_commit.clear()
        refresh_materialized_views()
        self.client.force_login(self.student)
        self.url = reverse("student_profile", args=[self.student.pk])

    def change_grade(self):
        """Every grade of one course to zero: moves each PO that course feeds."""
        with self.captureOnCommitCallbacks(execute=True), transaction.atomic():
            for grade in Grade.objects.filter(enrollment=self.enrollment):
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
        self.assertTrue(all(not c["up"] for c in response.context["moved"]))
        self.assertContains(response, "Since your last visit:")
        self.assertContains(response, " down ")
        # Seen: the next change is measured from the new scores.
        seen = SeenScores.objects.get(student=self.student).scores
        for change in response.context["moved"]:
            self.assertEqual(seen[change["code"]], change["new"])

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
        self.client.get(self.url)
        self.change_grade()
        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertEqual(message.to, ["student@example.com"])
        self.assertIn(" down ", message.body)
        self.assertIn(f"https://aculator.example{self.url}", message.body)
        course = self.grade.enrollment.offering.course
        self.assertIn(f"New grades in {course.code} {course.name} moved", message.body)
        self.assertIn(f"{course.code} {course.name} dersine giren", message.body)

    @override_settings(SCORE_CHANGE_EMAIL=True)
    def test_inside_a_request_the_email_waits_for_the_response(self):
        from django.core.signals import request_finished
        from django.http import HttpResponse
        from django.test import RequestFactory

        from .score_changes import SendAfterResponseMiddleware, _send_queued

        self.client.get(self.url)

        def view(request):
            self.change_grade()
            self.assertEqual(len(mail.outbox), 0)
            return HttpResponse("saved")

        response = SendAfterResponseMiddleware(view)(RequestFactory().post("/"))
        self.assertEqual(response.content, b"saved")
        self.assertEqual(len(mail.outbox), 0)
        # What request_finished runs once the server has written the response.
        uid = "grading.score_changes.send_queued"
        self.assertTrue(request_finished.disconnect(dispatch_uid=uid))
        request_finished.connect(_send_queued, dispatch_uid=uid)
        _send_queued()
        self.assertEqual(len(mail.outbox), 1)

    @override_settings(SCORE_CHANGE_EMAIL=True)
    def test_no_email_when_nothing_moved(self):
        with self.captureOnCommitCallbacks(execute=True), transaction.atomic():
            Grade.objects.get(pk=self.grade.pk).save()
        self.assertEqual(mail.outbox, [])

    @override_settings(SCORE_CHANGE_EMAIL=True)
    def test_a_failed_email_still_refreshes_the_scores(self):
        self.client.get(self.url)
        self.assertTrue(SeenScores.objects.get(student=self.student).scores, "the profile stored no scores")
        failing = mock.patch("grading.score_changes.EmailMessage.send", side_effect=OSError("no mail server"))
        with failing as send, self.assertLogs("grading", level="ERROR") as logs:
            self.change_grade()
        self.assertEqual(send.call_count, 1, "no email was tried")
        self.assertIn("1 failed", logs.output[-1])
        self.assertTrue(self.client.get(self.url).context["moved"])

    def test_a_reload_shows_the_notice_again(self):
        self.client.get(self.url)
        self.change_grade()
        self.assertTrue(self.client.get(self.url).context["moved"])
        self.assertContains(self.client.get(self.url), "Since your last visit:")

    def test_head_and_prefetch_do_not_use_the_notice_up(self):
        self.client.get(self.url)
        before = SeenScores.objects.get(student=self.student).scores
        self.change_grade()
        self.client.head(self.url)
        self.client.get(self.url, headers={"Sec-Purpose": "prefetch"})
        self.assertEqual(SeenScores.objects.get(student=self.student).scores, before)
        self.assertNotIn("score_notice", self.client.session)
        self.assertTrue(self.client.get(self.url).context["moved"])

    def test_the_notice_ends_after_an_hour(self):
        self.client.get(self.url)
        self.change_grade()
        self.client.get(self.url)
        session = self.client.session
        session["score_notice"]["at"] -= 3601
        session.save()
        self.assertEqual(self.client.get(self.url).context["moved"], [])

    @override_settings(SCORE_CHANGE_EMAIL=True)
    def test_email_in_english_and_turkish(self):
        self.client.get(self.url)
        self.change_grade()
        body = mail.outbox[0].body
        self.assertIn(" down ", body)
        self.assertIn("düştü", body)
        self.assertIn(" / ", mail.outbox[0].subject)

    @override_settings(SCORE_CHANGE_EMAIL=True)
    def test_one_refused_address_does_not_stop_the_others(self):
        other = Enrollment.objects.filter(offering=self.grade.enrollment.offering).exclude(
            student=self.student,
        ).first().student
        other.email = "refused@example.com"
        other.save()
        other.groups.add(Group.objects.get(name=STUDENT))
        # Both have seen their profiles, so both get an email.
        for user in (other, self.student):
            self.client.force_login(user)
            self.client.get(reverse("student_profile", args=[user.pk]))
        offering = self.grade.enrollment.offering
        sent_to = []

        def send(message, *args, **kwargs):
            if message.to == ["refused@example.com"]:
                raise OSError("550 mailbox unavailable")
            sent_to.extend(message.to)
            return 1

        failing = mock.patch("grading.score_changes.EmailMessage.send", autospec=True, side_effect=send)
        with failing, self.assertLogs("grading", level="ERROR"), \
                self.captureOnCommitCallbacks(execute=True), transaction.atomic():
            # Every grade of the offering to zero moves both students.
            Grade.objects.filter(enrollment__offering=offering).update(score=0)
            for grade in Grade.objects.filter(enrollment__offering=offering)[:1]:
                grade.save()
        self.assertIn("student@example.com", sent_to)

    @override_settings(SCORE_CHANGE_EMAIL=True)
    def test_a_po_shown_as_one_grade_is_not_emailed(self):
        assessment = self.grade.assessment
        user = get_user_model().objects.create_user(username="thin", email="thin@example.com")
        user.groups.add(Group.objects.get(name=STUDENT))
        with self.captureOnCommitCallbacks(execute=True), transaction.atomic():
            enrollment = Enrollment.objects.create(student=user, offering=assessment.offering)
            grade = Grade.objects.create(enrollment=enrollment, assessment=assessment, score=assessment.max_score / 2)
        connection.run_on_commit.clear()
        mail.outbox.clear()
        with self.captureOnCommitCallbacks(execute=True), transaction.atomic():
            grade.score = assessment.max_score
            grade.save()
        self.assertEqual([m for m in mail.outbox if m.to == ["thin@example.com"]], [])

    @override_settings(SCORE_CHANGE_EMAIL=True)
    def test_no_email_before_the_profile_was_ever_opened(self):
        self.change_grade()
        self.assertEqual(mail.outbox, [])

    @override_settings(SCORE_CHANGE_EMAIL=True)
    def test_a_po_seen_as_one_grade_is_not_emailed_when_it_gets_more(self):
        # Seen as "1 grade", then the rest of the offering's grades arrive.
        user = get_user_model().objects.create_user(username="thin2", email="thin2@example.com")
        user.groups.add(Group.objects.get(name=STUDENT))
        offering = self.grade.enrollment.offering
        assessments = list(offering.assessments.order_by("pk"))
        with self.captureOnCommitCallbacks(execute=True), transaction.atomic():
            enrollment = Enrollment.objects.create(student=user, offering=offering)
            Grade.objects.create(enrollment=enrollment, assessment=assessments[0], score=assessments[0].max_score / 2)
        connection.run_on_commit.clear()
        self.client.force_login(user)
        self.client.get(reverse("student_profile", args=[user.pk]))
        mail.outbox.clear()
        with self.captureOnCommitCallbacks(execute=True), transaction.atomic():
            for assessment in assessments[1:]:
                Grade.objects.create(enrollment=enrollment, assessment=assessment, score=assessment.max_score)
        self.assertEqual([m for m in mail.outbox if m.to == ["thin2@example.com"]], [])

    @override_settings(SCORE_CHANGE_EMAIL=True)
    def test_inactive_students_get_no_email(self):
        self.client.get(self.url)
        self.student.is_active = False
        self.student.save()
        self.change_grade()
        self.assertEqual(mail.outbox, [])
