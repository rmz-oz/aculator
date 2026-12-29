"""Ada on every page and the message to the people who make aculator."""

from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core import mail
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse

from . import agent, support
from .access import INSTRUCTOR
from .models import Course, CourseOffering, Term

TO = "team@example.com"
DRAFT = {"answer": "I cannot do that. The message is below.", "says": "Message", "show": "", "changes": [], "message": {"subject": "Mark sheet", "body": "It is slow for STUDENT_1."}}


@override_settings(SUPPORT_EMAIL=TO, CLAUDE_API_KEY="test", DEMO=False)
class SupportTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user("teacher", first_name="Ada", last_name="Teacher", email="teacher@example.com")
        cls.user.groups.add(Group.objects.get_or_create(name=INSTRUCTOR)[0])
        term = Term.objects.create(year=2026, season=Term.Season.FALL)
        cls.own, cls.other = (CourseOffering.objects.create(course=Course.objects.create(code=code, name=code, ects=5), term=term) for code in ("CSE900", "CSE901"))
        cls.own.instructors.add(cls.user)

    def setUp(self):
        cache.clear()
        self.client.force_login(self.user)

    def send(self, code=200, **data):
        answer = self.client.post(reverse("message"), {"subject": "Mark sheet", "body": "It is slow.", "at": "/offerings/1/sheet/", **data})
        self.assertEqual(answer.status_code, code)
        return answer.json()

    def test_the_message_says_who_and_where(self):
        self.send(subject="Mark\r\nBcc: x@example.com")
        sent, = mail.outbox
        self.assertEqual((sent.to, sent.reply_to, sent.bcc, sent.subject), ([TO], ["teacher@example.com"], [], "aculator: Mark Bcc: x@example.com"))
        self.assertIn("It is slow.", sent.body)
        self.assertIn("Ada Teacher, Instructor", sent.body)
        self.assertIn("/offerings/1/sheet/", sent.body)

    def test_empty_too_many_and_a_broken_post(self):
        self.send(400, body="  ")
        with patch("django.core.mail.EmailMessage.send", side_effect=OSError), self.assertLogs("grading.support", "WARNING"):
            self.assertIn("still here", self.send(502)["problem"])
        for _n in range(support.PER_PERSON - 1):
            self.send()
        self.send(429)

    @override_settings(SUPPORT_EMAIL="")
    def test_off_without_an_address(self):
        self.assertEqual(self.client.post(reverse("message"), {"body": "x"}).status_code, 404)
        with patch.object(agent, "_claude", return_value=DRAFT):
            self.assertNotIn("message", self.client.post(reverse("calendar_ask"), {"question": "It is slow"}).json())

    def test_ada_drafts_and_sends_nothing(self):
        with patch.object(agent, "_claude", return_value=DRAFT) as claude:
            answer = self.client.post(reverse("calendar_ask"), {"question": "It is slow", "at": reverse("mark_sheet", args=[self.own.pk])}).json()
        self.assertEqual(answer["message"], {"subject": "Mark sheet", "body": "It is slow for a student."})
        self.assertIn("the mark sheet of CSE900", claude.call_args.args[1])
        self.assertEqual(mail.outbox, [])

    def test_a_page_of_another_course_is_not_named(self):
        self.assertNotIn("CSE901", support.where(reverse("mark_sheet", args=[self.other.pk]), self.user))
        self.assertEqual(support.where("/nowhere/", self.user), "")

    def test_ada_is_on_the_page(self):
        self.assertContains(self.client.get(reverse("course_syllabus", args=[self.own.pk])), 'class="ada"')
