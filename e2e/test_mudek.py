"""The head's MÜDEK page: the parts, a course taken away, and a request that reaches the instructor's calendar."""

from datetime import date
from io import StringIO
from unittest import skipUnless
from unittest.mock import patch

from django.core.management import call_command
from django.test import override_settings, tag
from django.urls import reverse

from grading.demo import demo_user
from grading.models import HeadRequest

from . import test_a11y
from .test_flows import sync_playwright

if sync_playwright:
    from playwright.sync_api import expect


@tag("e2e")
@skipUnless(sync_playwright, "playwright is not installed")
@override_settings(DEMO=True, CLAUDE_API_KEY="")
class MudekTests(test_a11y.AccessibilityTests):
    # The tests of the pages run in their own class.
    for name in [name for name in dir(test_a11y.AccessibilityTests) if name.startswith("test_")]:
        locals()[name] = None
    del name

    def setUp(self):
        super().setUp()
        call_command("demo_data", students=60, stdout=StringIO())
        today = patch("django.utils.timezone.localdate", return_value=date(2026, 12, 28))
        today.start()
        self.addCleanup(today.stop)

    def test_the_parts_and_a_course_taken_away(self):
        self.sign_in_as("Head of department")
        page = self.page
        page.get_by_role("link", name="MÜDEK", exact=True).click()
        expect(page.locator("#readiness")).to_be_visible()
        expect(page.locator("#questions")).to_be_hidden()
        self.check("readiness")
        page.get_by_role("link", name="The evaluator's questions").click()
        expect(page.locator("#readiness")).to_be_hidden()
        page.locator(".visit-ask summary").first.click()
        self.check("questions")
        page.get_by_role("link", name="Parts", exact=True).click()
        page.locator("#part-PO3 summary").click()
        page.locator("#part-PO3").get_by_role("button", name="Score these parts separately").click()
        expect(page.locator("#part-PO3")).to_contain_text("Saved.")
        expect(page.locator("#part-PO3 .piece")).to_have_count(2)
        self.check("parts")
        page.get_by_role("link", name="Graduating class").click()
        page.get_by_role("button", name="Save the list").click()
        expect(page.locator("#class-title")).to_contain_text("Class of 2027")
        self.check("class")
        page.get_by_role("link", name="If a course goes").click()
        for button in page.locator("[data-course]").all():
            button.click()
        expect(page.locator(".without-said")).to_contain_text("Nobody would measure")
        self.check("without")
        page.get_by_role("link", name="New at MÜDEK").click()
        expect(page.locator("#news")).to_contain_text("version 3.2")
        self.check("news")

    def test_a_request_reaches_the_instructor(self):
        teacher, head = demo_user("instructor"), demo_user("head")
        self.client.force_login(head)
        self.client.post(reverse("requests_send"), {"to": teacher.pk, "text": "Hello,\nplease add the syllabus."})
        self.sign_in_as("Instructor")
        page = self.page
        page.locator("[data-note]").click()
        expect(page.locator(".month-talk")).to_contain_text("please add the syllabus.")
        page.get_by_role("button", name="I have done it").click()
        expect(page.locator("[data-note]")).to_have_count(0)
        self.assertIsNotNone(HeadRequest.objects.get().done_at)
