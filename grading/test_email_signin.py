"""Instructors sign in with a link sent by email (email_signin.py, mail.py)."""

import json
import re
import urllib.error
from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core import mail
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from . import email_signin
from .access import HEAD, INSTRUCTOR, STUDENT


@override_settings(EMAIL_SIGN_IN=True, SITE_URL="")
class EmailSignInTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        users = get_user_model().objects
        cls.people = {}
        for name, group in (("teacher", INSTRUCTOR), ("student", STUDENT), ("head", HEAD)):
            cls.people[name] = users.create_user(name, email=f"{name}@example.com", first_name=name.title())
            cls.people[name].groups.add(Group.objects.get_or_create(name=group)[0])

    def setUp(self):
        cache.clear()

    def request_link(self, address="teacher@example.com"):
        return self.client.post(reverse("email_link"), {"email": address})

    def link(self):
        return re.search(r"http://testserver(/accounts/email/\S+)", mail.outbox[-1].body).group(1)

    def signed_in(self):
        return "_auth_user_id" in self.client.session

    def test_the_link_signs_in_once(self):
        self.request_link("Teacher@Example.com")
        self.assertEqual(mail.outbox[0].to, ["teacher@example.com"])
        link = self.link()
        self.assertContains(self.client.get(link), "Hello Teacher")
        self.assertFalse(self.signed_in())  # opening it is not enough
        self.assertRedirects(self.client.post(link), reverse("home"), fetch_redirect_response=False)
        self.assertTrue(self.signed_in())
        self.client.logout()
        self.assertEqual(self.client.post(link).status_code, 410)
        self.assertFalse(self.signed_in())

    def test_the_page_does_not_tell_who_has_an_account(self):
        pages = [self.request_link(a) for a in ("teacher@example.com", "student@example.com", "head@example.com", "nobody@example.com")]
        self.assertEqual(len({re.sub(r"nonce=\"\S+\"|value=\"\S+\"", "", p.content.decode()) for p in pages}), 1)
        self.assertEqual([m.to for m in mail.outbox], [["teacher@example.com"]])

    def test_old_changed_and_made_up_links_do_nothing(self):
        teacher = self.people["teacher"]
        token = email_signin.make_token(teacher)
        with patch("django.core.signing.time.time", return_value=(timezone.now() + timedelta(minutes=16)).timestamp()):
            self.assertIsNone(email_signin.user_of(token))
        self.assertIsNone(email_signin.user_of(token[:-2] + "xx"))
        self.assertIsNone(email_signin.user_of(email_signin.make_token(self.people["head"])))
        self.assertEqual(email_signin.user_of(token), teacher)
        teacher.is_active = False
        teacher.save()
        self.assertIsNone(email_signin.user_of(token))

    def test_five_links_an_hour(self):
        for _ in range(7):
            self.assertEqual(self.request_link().status_code, 200)
        self.assertEqual(len(mail.outbox), email_signin.PER_ADDRESS)

    def test_a_wrong_address_is_said(self):
        self.assertContains(self.request_link("teacher"), "Type your email address.")

    def test_a_mail_server_that_fails_does_not_break_the_page(self):
        with patch("grading.email_signin.send_mail", side_effect=OSError), self.assertLogs("grading.email_signin", "ERROR"):
            self.assertEqual(self.request_link().status_code, 200)

    @override_settings(EMAIL_SIGN_IN=False)
    def test_off_by_default(self):
        self.assertEqual(self.client.get(reverse("email_link")).status_code, 404)
        self.assertEqual(self.client.post(reverse("email_enter", args=["x"])).status_code, 404)
        self.assertNotContains(self.client.get(reverse("login")), reverse("email_link"))

    @override_settings(EMAIL_BACKEND="grading.mail.BrevoBackend", BREVO_API_KEY="k", DEFAULT_FROM_EMAIL="aculator <a@example.com>")
    def test_over_https(self):
        with patch("grading.mail.urllib.request.urlopen") as urlopen:
            self.request_link()
        sent = urlopen.call_args.args[0]
        body = json.loads(sent.data)
        self.assertEqual(sent.full_url, "https://api.brevo.com/v3/smtp/email")
        self.assertEqual((body["sender"], body["to"]), ({"email": "a@example.com", "name": "aculator"}, [{"email": "teacher@example.com"}]))
        with patch("grading.mail.urllib.request.urlopen", side_effect=urllib.error.URLError("x")), self.assertLogs("grading.email_signin", "ERROR"):
            self.request_link()
